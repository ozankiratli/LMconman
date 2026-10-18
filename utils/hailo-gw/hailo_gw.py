#!/usr/bin/env python3
"""hailo-gw: OpenAI-compatible inference gateway for a Hailo-10H (HailoRT 5.4.0).

A worker process the gateway starts owns the NPU, and does each swap, answer and
transcription the gateway hands it, so that the gateway's own process goes on
answering while a model writes, which HailoRT does not let the process that calls
it do. The gateway gives the NPU to one request at a time, in the order the
requests came, through a line of tickets, so it MUST run with exactly one uvicorn
worker. A streamed chat request sent with the header X-Queue-Place: 1 is told its
place in the line while it waits, as LMconman's manual describes: a comment line
": queue-place N", N the requests ahead of it, the one being answered included,
when N changes and every PLACE_EVERY_S seconds, then ": queue-place 0" at its
turn; an error once its turn has come is the line ": queue-error" and a JSON
object of the status it would have answered and its "error". A request whose
client has gone leaves the line.

Model layout (measured on HailoRT 5.4.0, 2026-10-10):
  * The NPU holds ONE large "slot" model (VLM or LLM) plus Whisper: the device has
    a single KV cache ("KV-Cache is already in use by another model").
  * A slot model can be released and another loaded on the same VDevice, so a
    swap replaces only the slot model and Whisper stays loaded. Cost ~9-37 s.
    (On 5.1.1 an LLM could not follow a released VLM; if an in-place swap fails,
    the gateway falls back to a full VDevice rebuild.)
  A request naming a different slot model triggers a swap; after
  HAILO_GW_IDLE_RETURN_S of inactivity the default model returns.

Models are read at startup from HAILO_GW_MODEL_DIR: every .hef in its vlm/, llm/
and stt/ subfolders, a file or a symlink to one, is a model of that kind, and its
id is the file name without .hef, lowercased. stt/ holds at most one model.

Endpoints
  GET  /healthz                  unauthenticated liveness check + loaded models
  GET  /v1/models                all models found (slot models + Whisper)
  POST /v1/chat/completions      routed by "model"; image parts need a VLM
  POST /v1/audio/transcriptions  Whisper; accepts any audio ffmpeg can decode

Configuration comes from the environment; see hailo-gw.env. The API key comes from
the file HAILO_GW_API_KEY_FILE names, /etc/hailo-gw/api-key by default.
Prompts, images and audio are never logged; only sizes and timings are.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import io
import json
import logging
import multiprocessing
import os
import secrets
import subprocess
import tempfile
import threading
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass

import numpy as np
from fastapi import Body, Depends, FastAPI, File, Form, Header, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from hailo_platform.genai import LLM, VLM, Speech2Text, Speech2TextTask, VDevice

logging.basicConfig(level=os.environ.get("HAILO_GW_LOG_LEVEL", "INFO"),
                    format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("hailo-gw")


# --------------------------------------------------------------------------- config
def _env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"required environment variable {name} is not set")
    return value


def _flag(name: str, default: str) -> bool:
    return _env(name, default).strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class SlotModel:
    id: str
    kind: str      # "vlm" or "llm"
    hef: str


def _hefs(folder: str) -> list[tuple[str, str]]:
    """[(id, path)] for every .hef in `folder`, a file or a symlink to one, sorted by
    name; [] when the folder does not exist. The id is the name without .hef, lowercased."""
    if not os.path.isdir(folder):
        return []
    found = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".hef"):
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            raise RuntimeError(f"{path} is not a file, or is a link to nothing")
        found.append((name[:-len(".hef")].lower(), path))
    return found


def _scan_models(model_dir: str) -> tuple[dict[str, SlotModel], tuple[str, str] | None]:
    """Slot models from <model_dir>/vlm and <model_dir>/llm -> {id: SlotModel}, and
    Whisper from <model_dir>/stt -> (id, path), or None when stt/ holds no .hef."""
    if not os.path.isdir(model_dir):
        raise RuntimeError(f"HAILO_GW_MODEL_DIR {model_dir!r} is not a directory")
    models: dict[str, SlotModel] = {}
    for kind in ("vlm", "llm"):
        for mid, path in _hefs(os.path.join(model_dir, kind)):
            if mid in models:
                raise RuntimeError(f"two models named {mid!r}: {models[mid].hef} and {path}")
            models[mid] = SlotModel(mid, kind, path)
    if not models:
        raise RuntimeError(f"no .hef in {model_dir}/vlm or {model_dir}/llm; models go in its vlm/, llm/ and stt/")
    stt = _hefs(os.path.join(model_dir, "stt"))
    if len(stt) > 1:
        raise RuntimeError(f"{model_dir}/stt holds {len(stt)} models ({', '.join(p for _, p in stt)}); keep one")
    if stt and stt[0][0] in models:
        raise RuntimeError(f"two models named {stt[0][0]!r}: {models[stt[0][0]].hef} and {stt[0][1]}")
    return models, (stt[0] if stt else None)


def _read_key(path: str) -> bytes:
    """The key in `path`: the file's whole content, without surrounding whitespace. Errors
    name the file, never its content."""
    try:
        with open(path, encoding="utf-8") as f:
            key = f.read().strip()
    except OSError as exc:
        raise RuntimeError(f"cannot read the key file {path}: {exc.strerror}") from None
    if len(key) < 32 or any(c.isspace() for c in key):
        raise RuntimeError(f"the key file {path} must hold one key of at least 32 characters, on one line")
    return key.encode()


if "HAILO_GW_API_KEY" in os.environ:
    raise RuntimeError("HAILO_GW_API_KEY is no longer read: the key goes in the file HAILO_GW_API_KEY_FILE names; "
                       "move it there and remove it from the environment file")
API_KEY = _read_key(_env("HAILO_GW_API_KEY_FILE", "/etc/hailo-gw/api-key"))

for _replaced in ("HAILO_GW_SLOT_MODELS", "HAILO_GW_STT_ENABLE", "HAILO_GW_STT_ID", "HAILO_GW_STT_HEF"):
    if _replaced in os.environ:
        raise RuntimeError(f"{_replaced} is no longer read: models come from HAILO_GW_MODEL_DIR's vlm/, llm/ "
                           "and stt/ folders; remove it from the environment file")

MODEL_DIR = _env("HAILO_GW_MODEL_DIR", "/opt/hailo-gw/models")
SLOT_MODELS, _STT = _scan_models(MODEL_DIR)
DEFAULT_MODEL = _env("HAILO_GW_DEFAULT_MODEL", next(iter(SLOT_MODELS)))
if DEFAULT_MODEL not in SLOT_MODELS:
    raise RuntimeError(f"HAILO_GW_DEFAULT_MODEL {DEFAULT_MODEL!r} is not among the models in "
                       f"{MODEL_DIR}/vlm and {MODEL_DIR}/llm: {', '.join(SLOT_MODELS)}")
IDLE_RETURN_S = int(_env("HAILO_GW_IDLE_RETURN_S", "900"))     # 0 = never swap back

STT_ENABLED = _STT is not None
STT_ID, STT_HEF = _STT if _STT else ("", "")

DEFAULT_MAX_TOKENS = int(_env("HAILO_GW_DEFAULT_MAX_TOKENS", "512"))
STRIP_THINK = _flag("HAILO_GW_STRIP_THINK", "1")
# Whisper chunking: cut at the quietest 100 ms between MIN and MAX seconds.
# Chunks exist so chat requests can interleave with long transcriptions; 0 = no chunking.
STT_CHUNK_MAX_S = float(_env("HAILO_GW_STT_CHUNK_MAX_S", "60"))
STT_CHUNK_MIN_S = float(_env("HAILO_GW_STT_CHUNK_MIN_S", "40"))
if STT_CHUNK_MAX_S > 0 and not 0 < STT_CHUNK_MIN_S < STT_CHUNK_MAX_S:
    raise RuntimeError("need 0 < HAILO_GW_STT_CHUNK_MIN_S < HAILO_GW_STT_CHUNK_MAX_S")
# Empty = let HailoRT decide (5.4 defaults to language=None).
STT_DEFAULT_LANG = _env("HAILO_GW_STT_LANGUAGE", "en").strip().lower()
MAX_BODY = int(_env("HAILO_GW_MAX_BODY_MB", "50")) * 1024 * 1024
FFMPEG_TIMEOUT_S = int(_env("HAILO_GW_FFMPEG_TIMEOUT_S", "120"))

SAMPLE_RATE = 16_000
TOKENS_PER_MESSAGE = 8        # rough allowance for chat-template markup per message
MIN_COMPLETION_TOKENS = 32    # refuse rather than return a near-empty answer
STRIP_MARKERS = ("<|im_end|>", "<|endoftext|>", "<|eot_id|>")
PLACE_EVERY_S = 5             # a waiting request is told its place at least this often
PLACE_LOOK_S = 0.2            # how often a request told its place looks at it


# --------------------------------------------------------------------------- errors
class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str = "invalid_request_error"):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


def _error(status: int, message: str, code: str = "invalid_request_error") -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"error": {"message": message, "type": code, "code": code}})


# --------------------------------------------------------------------------- NPU
def _val(x):
    """HailoRT getters: some are methods, some may be properties."""
    return x() if callable(x) else x


class Line:
    """The order in which requests have the NPU: each takes a ticket, and the oldest ticket
    waiting has the NPU once it is free. A ticket's place is the number of tickets ahead of it,
    the one that has the NPU included."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._waiting: deque[object] = deque()
        self._busy = False

    def take(self) -> object:
        """A new ticket, at the back of the line."""
        with self._changed:
            ticket = object()
            self._waiting.append(ticket)
            return ticket

    def _its_turn(self, ticket: object) -> bool:
        return not self._busy and self._waiting[0] is ticket

    def wait(self, ticket: object, timeout: float) -> int | None:
        """None once `ticket` has the NPU, which is then its own until release(); otherwise its
        place, after at most `timeout` seconds or the next change in the line."""
        with self._changed:
            if not self._its_turn(ticket) and timeout > 0:
                self._changed.wait(timeout)
            if self._its_turn(ticket):
                self._waiting.popleft()
                self._busy = True
                return None
            return self._waiting.index(ticket) + (1 if self._busy else 0)

    def leave(self, ticket: object) -> None:
        """Takes `ticket` out of the line, if it is still waiting."""
        with self._changed:
            if ticket in self._waiting:
                self._waiting.remove(ticket)
                self._changed.notify_all()

    def release(self) -> None:
        """Frees the NPU for the next ticket."""
        with self._changed:
            self._busy = False
            self._changed.notify_all()

    def take_if_idle(self) -> bool:
        """Has the NPU at once when no ticket has it or waits for it; release() frees it."""
        with self._changed:
            if self._busy or self._waiting:
                return False
            self._busy = True
            return True

    @contextmanager
    def turn(self):
        """Waits, telling no one, for a turn with the NPU, and frees it after."""
        ticket = self.take()
        try:
            while self.wait(ticket, PLACE_EVERY_S) is not None:
                pass
        except BaseException:
            self.leave(ticket)
            raise
        try:
            yield
        finally:
            self.release()


class Npu:
    """In the worker process: owns the VDevice, the slot model and Whisper, and is used by one
    command at a time."""

    def __init__(self) -> None:
        self.vdevice = None
        self.slot: SlotModel | None = None
        self.model = None
        self.stt = None
        self.frame_shape: tuple[int, ...] = ()
        self.frame_dtype = np.dtype(np.uint8)
        self._bring_up(SLOT_MODELS[DEFAULT_MODEL])

    # --- lifecycle ------------------------------------------------------------
    def _teardown(self) -> None:
        for name in ("model", "stt"):
            obj = getattr(self, name)
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    log.exception("failed to release %s", name)
                setattr(self, name, None)
        if self.vdevice is not None:
            try:
                self.vdevice.release()
            except Exception:
                log.exception("failed to release VDevice")
            self.vdevice = None
        self.slot = None

    def _load_slot(self, slot: SlotModel) -> None:
        """Load `slot` onto the existing VDevice and record its frame format."""
        t0 = time.monotonic()
        cls = VLM if slot.kind == "vlm" else LLM
        self.model = cls(self.vdevice, slot.hef)
        if slot.kind == "vlm":
            self.frame_shape = tuple(int(d) for d in _val(self.model.input_frame_shape))
            self.frame_dtype = np.dtype(_val(self.model.input_frame_format_type))
        self.slot = slot
        log.info("slot model %s (%s) loaded in %.1fs%s", slot.id, slot.kind, time.monotonic() - t0,
                 f", frame {self.frame_shape}" if slot.kind == "vlm" else "")

    def _bring_up(self, slot: SlotModel) -> None:
        """Fresh VDevice: slot model first, then Whisper."""
        try:
            self.vdevice = VDevice()
            self._load_slot(slot)
            if STT_ENABLED:
                t0 = time.monotonic()
                self.stt = Speech2Text(self.vdevice, STT_HEF)
                log.info("Whisper loaded from %s in %.1fs", STT_HEF, time.monotonic() - t0)
        except Exception:
            self._teardown()
            raise

    def _swap_in_place(self, target: SlotModel) -> None:
        """Replace only the slot model; Whisper stays loaded."""
        if self.model is not None:
            self.model.release()
            self.model = None
        self.slot = None
        self._load_slot(target)

    def ensure(self, model_id: str) -> None:
        """Make `model_id` the loaded slot model."""
        if self.slot is not None and self.slot.id == model_id:
            return
        target = SLOT_MODELS[model_id]
        log.info("swap %s -> %s", self.slot.id if self.slot else "(none)", model_id)
        if self.vdevice is not None:
            try:
                self._swap_in_place(target)
                return
            except Exception:
                log.exception("in-place swap to %s failed; rebuilding the VDevice", model_id)
        self._teardown()
        try:
            self._bring_up(target)
        except Exception:
            log.exception("loading %s failed; restoring default %s", model_id, DEFAULT_MODEL)
            if model_id != DEFAULT_MODEL:
                try:
                    self._bring_up(SLOT_MODELS[DEFAULT_MODEL])
                except Exception:
                    log.exception("restoring default model failed; NPU is empty")
            raise ApiError(503, f"could not load model {model_id}", "server_error") from None

    def ensure_any(self) -> None:
        """Make sure Whisper is loaded (recovers after a failed swap left the NPU empty)."""
        if self.stt is None or self.vdevice is None:
            self._teardown()
            self.ensure(DEFAULT_MODEL)

    def state(self) -> dict:
        """The slot model's id, or None, and the ids of the models loaded."""
        loaded = [self.slot.id] if self.slot else []
        if self.stt is not None:
            loaded.append(STT_ID)
        return {"slot": self.slot.id if self.slot else None, "loaded": loaded}

    def close(self) -> None:
        self._teardown()


def _npu_worker(conn, make_npu=None) -> None:
    """The worker process: makes the Npu, the default model loaded, as `npu`, and does each
    command the gateway's process sends through `conn`, one at a time, answering with what came
    of it and the NPU's state: "chat" with a ChatRequest, "hear" with a chunk of audio, "ensure"
    with a slot model's id, and "close". `make_npu` makes the Npu, Npu itself unless given."""
    global npu
    npu = (make_npu or Npu)()
    conn.send(("ready", npu.state()))
    while True:
        try:
            kind, *args = conn.recv()
        except EOFError:
            npu.close()
            return
        try:
            if kind == "close":
                npu.close()
                conn.send(("ok", None, npu.state()))
                return
            if kind == "chat":
                result = _answer(*args)
            elif kind == "hear":
                result = _hear(*args)
            else:
                result = npu.ensure(*args)
            conn.send(("ok", result, npu.state()))
        except ApiError as exc:
            conn.send(("refused", (exc.status, exc.message, exc.code), npu.state()))
        except Exception:
            log.exception("%s failed in the NPU worker", kind)
            conn.send(("failed", None, npu.state()))


class NpuWorker:
    """In the gateway's process: the worker process that owns the NPU, started here and spoken to
    through a pipe, so that this process goes on answering while a model writes; and the line in
    which requests wait for it. Every command to the worker is sent during a turn. A worker that
    has stopped is started again, and the request that found it stopped is answered 503."""

    def __init__(self, make_npu=None) -> None:
        self.line = Line()
        self.last_used = time.monotonic()
        self._make_npu = make_npu
        self._stop = threading.Event()
        self._start()
        self._idle_thread = None
        if IDLE_RETURN_S > 0:
            self._idle_thread = threading.Thread(target=self._idle_loop, name="idle-return", daemon=True)
            self._idle_thread.start()

    def _start(self) -> None:
        """Starts a worker process and waits until its default model is loaded."""
        context = multiprocessing.get_context("spawn")
        self._conn, child = context.Pipe()
        self._process = context.Process(target=_npu_worker, args=(child, self._make_npu), name="hailo-gw-npu",
                                        daemon=True)
        self._process.start()
        child.close()
        _ready, self._state = self._conn.recv()

    @property
    def slot(self) -> str | None:
        """The id of the slot model loaded, or None."""
        return self._state["slot"]

    def _call(self, *command):
        """What the worker made of `command`; call during a turn."""
        try:
            self._conn.send(command)
            kind, result, self._state = self._conn.recv()
        except (EOFError, OSError):
            log.error("the NPU worker stopped (exit code %s); starting another", self._process.exitcode)
            self._process.join(5)
            self._start()
            raise ApiError(503, "the NPU worker stopped and was started again", "server_error") from None
        if kind == "refused":
            raise ApiError(*result)
        if kind == "failed":
            raise ApiError(500, "internal inference error", "server_error")
        return result

    def chat(self, req: "ChatRequest", t0: float) -> dict:
        """The worker's answer to `req`, as _answer gives it; call during a turn."""
        try:
            return self._call("chat", req, t0)
        finally:
            self.last_used = time.monotonic()

    def hear(self, chunk, language: str) -> str:
        """What the worker hears in `chunk`, as _hear gives it; call during a turn."""
        try:
            return self._call("hear", chunk, language)
        finally:
            self.last_used = time.monotonic()

    def _idle_loop(self) -> None:
        while not self._stop.wait(30):
            if self.slot == DEFAULT_MODEL:
                continue
            if time.monotonic() - self.last_used < IDLE_RETURN_S:
                continue
            if not self.line.take_if_idle():
                continue      # busy or requests waiting: try again later
            try:
                if time.monotonic() - self.last_used >= IDLE_RETURN_S:
                    log.info("idle for %ds: returning to default model", IDLE_RETURN_S)
                    self._call("ensure", DEFAULT_MODEL)
            except Exception:
                log.exception("idle return to default failed")
            finally:
                self.line.release()

    def status(self) -> dict:
        return {"loaded": list(self._state["loaded"]), "default": DEFAULT_MODEL}

    def close(self) -> None:
        """Waits for a turn, has the worker release the NPU and stop, and waits for it."""
        self._stop.set()
        with self.line.turn():
            try:
                self._conn.send(("close",))
                self._conn.recv()
            except (EOFError, OSError):
                pass
        self._process.join(30)


npu = None    # in the gateway's process the NpuWorker; in the worker process its Npu


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global npu
    npu = NpuWorker()
    log.info("ready: %s (available: %s)", ", ".join(npu.status()["loaded"]), ", ".join(SLOT_MODELS))
    try:
        yield
    finally:
        npu.close()
        npu = None


app = FastAPI(title="hailo-gw", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(ApiError)
async def _api_error_handler(_request: Request, exc: ApiError):
    return _error(exc.status, exc.message, exc.code)


@app.exception_handler(Exception)
async def _unhandled_handler(request: Request, _exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return _error(500, "internal inference error", "server_error")


@app.middleware("http")
async def _limit_body(request: Request, call_next):
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY:
        return _error(413, "request body too large")
    return await call_next(request)


def require_key(request: Request) -> None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token.strip().encode(), API_KEY):
        raise ApiError(401, "invalid or missing API key", "authentication_error")


# --------------------------------------------------------------------------- chat helpers
def _decode_image(url, idx: int) -> Image.Image:
    # Only inline data: URLs. Fetching remote URLs would turn the Pi into an SSRF relay.
    if not isinstance(url, str) or not url.startswith("data:"):
        raise ApiError(400, f"messages[{idx}]: only base64 data: image URLs are accepted")
    header, sep, payload = url.partition(",")
    if not sep or ";base64" not in header:
        raise ApiError(400, f"messages[{idx}]: image data URL must be base64-encoded")
    try:
        raw = base64.b64decode("".join(payload.split()), validate=True)
        img = Image.open(io.BytesIO(raw))
        img.load()
        return ImageOps.exif_transpose(img).convert("RGB")
    except (binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ApiError(400, f"messages[{idx}]: could not decode image ({exc})") from None


def _parse_messages(messages) -> list[tuple[str, list[tuple[str, object]]]]:
    """OpenAI messages -> [(role, [("text", str) | ("image", PIL.Image), ...]), ...]"""
    if not isinstance(messages, list) or not messages:
        raise ApiError(400, "messages must be a non-empty list")
    parsed = []
    for i, msg in enumerate(messages):
        if not isinstance(msg, dict):
            raise ApiError(400, f"messages[{i}] must be an object")
        role = "system" if msg.get("role") == "developer" else msg.get("role")
        if role not in ("system", "user", "assistant"):
            raise ApiError(400, f"messages[{i}]: unsupported role {role!r}")
        content = msg.get("content") or ""
        parts: list[tuple[str, object]] = []
        if isinstance(content, str):
            parts.append(("text", content))
        elif isinstance(content, list):
            for part in content:
                ptype = part.get("type") if isinstance(part, dict) else None
                if ptype == "text":
                    parts.append(("text", str(part.get("text", ""))))
                elif ptype == "image_url":
                    ref = part.get("image_url")
                    parts.append(("image", _decode_image(ref.get("url") if isinstance(ref, dict) else ref, i)))
                else:
                    raise ApiError(400, f"messages[{i}]: unsupported content part {ptype!r}")
        else:
            raise ApiError(400, f"messages[{i}]: content must be a string or a list")
        parsed.append((role, parts))
    return parsed


def _pick_model(requested, has_images: bool) -> str:
    """Which slot model serves this request. Avoids swaps when the client doesn't care."""
    if requested:
        if requested not in SLOT_MODELS:
            raise ApiError(404, f"unknown model {requested!r}; available: {', '.join(SLOT_MODELS)}",
                           "model_not_found")
        if has_images and SLOT_MODELS[requested].kind != "vlm":
            raise ApiError(400, f"model {requested!r} does not accept images")
        return requested
    current = npu.slot.id if npu.slot else DEFAULT_MODEL
    if not has_images or SLOT_MODELS[current].kind == "vlm":
        return current
    if SLOT_MODELS[DEFAULT_MODEL].kind == "vlm":
        return DEFAULT_MODEL
    for mid, m in SLOT_MODELS.items():
        if m.kind == "vlm":
            return mid
    raise ApiError(400, "image input requires a vision model, and none is configured")


def _llm_prompt(parsed) -> list[dict]:
    return [{"role": role, "content": "\n".join(v for k, v in parts if k == "text")}
            for role, parts in parsed]


def _to_frame(img: Image.Image) -> np.ndarray:
    h, w = npu.frame_shape[-3], npu.frame_shape[-2]
    # Letterbox rather than stretch or crop: keeps the whole picture and its proportions.
    padded = ImageOps.pad(img, (w, h), color=(0, 0, 0), method=Image.Resampling.BICUBIC)
    # np.array, not np.asarray: a fresh writable copy. HailoRT rejects read-only buffers.
    return np.array(padded, dtype=npu.frame_dtype).reshape(npu.frame_shape)


def _vlm_prompt(parsed) -> tuple[list[dict], list[np.ndarray]]:
    prompt, frames = [], []
    for role, parts in parsed:
        content = []
        for kind, value in parts:
            if kind == "text":
                content.append({"type": "text", "text": value})
            else:
                content.append({"type": "image"})
                frames.append(_to_frame(value))
        prompt.append({"role": role, "content": content})
    return prompt, frames


def _estimate_prompt_tokens(model, parsed) -> int:
    # Text only: image tokens are not counted, so VLM prompts can still overflow.
    total = 0
    for _role, parts in parsed:
        total += TOKENS_PER_MESSAGE
        total += sum(len(model.tokenize(v)) for k, v in parts if k == "text" and v)
    return total


def _split_reasoning(text: str) -> tuple[str, str | None]:
    """DeepSeek-R1 style output -> (answer, reasoning). The chat template may already have
    emitted the opening <think>, so only the closing tag is reliable."""
    if "</think>" in text:
        reasoning, _, answer = text.rpartition("</think>")
        return answer.strip(), reasoning.replace("<think>", "", 1).strip()
    if text.lstrip().startswith("<think>"):
        return "", text.replace("<think>", "", 1).strip()      # ran out while still thinking
    return text, None


def _sse(resp_id: str, created: int, model_id: str, message: dict, finish: str):
    # Pseudo-streaming: the answer is generated in full, then sent as SSE chunks.
    base = {"id": resp_id, "object": "chat.completion.chunk", "created": created, "model": model_id}
    body_delta = {k: v for k, v in message.items() if k != "role"}
    for delta, reason in (({"role": "assistant", "content": ""}, None), (body_delta, None), ({}, finish)):
        chunk = {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"


# --------------------------------------------------------------------------- audio helpers
def _decode_audio(upload: UploadFile) -> np.ndarray:
    """Any container/codec -> float32 mono 16 kHz in [-1, 1), as Speech2Text requires."""
    # A temp file, not a pipe: MP4/M4A with the index at the end cannot be read from a pipe.
    with tempfile.NamedTemporaryFile(prefix="hailo-gw-", suffix=".audio") as tmp:
        size = 0
        while chunk := upload.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_BODY:
                raise ApiError(413, "audio file too large")
            tmp.write(chunk)
        tmp.flush()
        if size == 0:
            raise ApiError(400, "empty audio file")
        try:
            proc = subprocess.run(
                ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", tmp.name,
                 "-vn", "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"],
                capture_output=True, timeout=FFMPEG_TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired:
            raise ApiError(400, "audio decoding timed out") from None
    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip()[:300]
        raise ApiError(400, f"could not decode audio: {detail}")
    audio = np.frombuffer(proc.stdout, dtype="<f4")
    if audio.size == 0:
        raise ApiError(400, "audio contained no samples")
    return np.clip(audio, -1.0, np.nextafter(np.float32(1), np.float32(0))).astype(np.float32)


def _quiet_chunks(audio: np.ndarray) -> list[tuple[int, np.ndarray]]:
    """Split into chunks <= STT_CHUNK_MAX_S, cutting at the quietest 100 ms frame between
    STT_CHUNK_MIN_S and STT_CHUNK_MAX_S. Hailo's built-in segmentation was observed to drop
    whole sentences, and fixed 10 s cuts split words. Returns (start_sample, chunk) pairs."""
    if STT_CHUNK_MAX_S <= 0:
        return [(0, audio)]
    max_n, min_n = int(STT_CHUNK_MAX_S * SAMPLE_RATE), int(STT_CHUNK_MIN_S * SAMPLE_RATE)
    frame = SAMPLE_RATE // 10
    chunks, start = [], 0
    while len(audio) - start > max_n:
        region = audio[start + min_n:start + max_n]
        frames = region[: len(region) // frame * frame].reshape(-1, frame)
        quietest = int(np.argmin(np.sqrt((frames ** 2).mean(axis=1))))
        cut = start + min_n + quietest * frame + frame // 2
        chunks.append((start, audio[start:cut]))
        start = cut
    chunks.append((start, audio[start:]))
    return chunks


# --------------------------------------------------------------------------- endpoints
@app.get("/healthz")
def healthz():
    return {"status": "ok" if npu.slot else "degraded", **npu.status()}


@app.get("/v1/models", dependencies=[Depends(require_key)])
def list_models():
    ids = list(SLOT_MODELS) + ([STT_ID] if STT_ENABLED else [])
    return {"object": "list",
            "data": [{"id": mid, "object": "model", "created": 0, "owned_by": "hailo"} for mid in ids]}


@dataclass
class ChatRequest:
    """A chat request's body, its messages parsed, and its settings."""
    body: dict
    parsed: list
    has_images: bool
    max_tokens: int
    temperature: float
    top_p: float | None


def _chat_request(body: dict) -> ChatRequest:
    """`body` checked before it takes a ticket: refuses what the gateway does not take, and a model
    named that does not exist or does not read the images sent."""
    if body.get("n", 1) != 1:
        raise ApiError(400, "n > 1 is not supported")
    parsed = _parse_messages(body.get("messages"))
    has_images = any(kind == "image" for _role, parts in parsed for kind, _v in parts)

    try:
        max_tokens = int(body.get("max_completion_tokens") or body.get("max_tokens") or DEFAULT_MAX_TOKENS)
        temperature = min(max(float(body.get("temperature", 0.7)), 0.01), 2.0)
        top_p = None if body.get("top_p") is None else float(body["top_p"])
    except (TypeError, ValueError):
        raise ApiError(400, "max_tokens, temperature and top_p must be numbers") from None
    if max_tokens <= 0:
        raise ApiError(400, "max_tokens must be positive")
    if body.get("model"):
        _pick_model(body["model"], has_images)
    return ChatRequest(body, parsed, has_images, max_tokens, temperature, top_p)


def _answer(req: ChatRequest, t0: float) -> dict:
    """In the worker process: the answer to `req`; `t0` is when it took its ticket. Returns its
    model, its message, its finish reason and its counts."""
    model_id = _pick_model(req.body.get("model"), req.has_images)
    npu.ensure(model_id)
    t_swap = time.monotonic() - t0
    model, is_vlm = npu.model, npu.slot.kind == "vlm"

    if is_vlm:
        prompt, frames = _vlm_prompt(req.parsed)
    else:
        prompt, frames = _llm_prompt(req.parsed), None

    capacity = int(_val(model.max_context_capacity))
    prompt_est = _estimate_prompt_tokens(model, req.parsed)
    budget = capacity - prompt_est
    if budget < MIN_COMPLETION_TOKENS:
        raise ApiError(400, f"prompt is about {prompt_est} tokens but the model context is {capacity}",
                       "context_length_exceeded")
    max_new = min(req.max_tokens, budget)
    kwargs = {"temperature": req.temperature, "max_generated_tokens": max_new}
    if req.top_p is not None:
        kwargs["top_p"] = req.top_p

    model.clear_context()   # the API is stateless: the client always sends full history
    try:
        if is_vlm:
            text = model.generate_all(prompt=prompt, frames=frames, **kwargs)
        else:
            text = model.generate_all(prompt=prompt, **kwargs)
        used = int(_val(model.get_context_usage_size))
        completion_tokens = len(model.tokenize(text)) if text else 0
    finally:
        model.clear_context()

    text = text or ""
    for marker in STRIP_MARKERS:
        text = text.replace(marker, "")
    text = text.strip()
    finish = "length" if completion_tokens >= max_new else "stop"
    prompt_tokens = max(used - completion_tokens, 0)

    message = {"role": "assistant", "content": text}
    if STRIP_THINK:
        answer, reasoning = _split_reasoning(text)
        if reasoning is not None:
            message = {"role": "assistant", "content": answer, "reasoning_content": reasoning}

    log.info("chat model=%s images=%d prompt=%d completion=%d finish=%s swap=%.1fs total=%.1fs",
             model_id, len(frames or []), prompt_tokens, completion_tokens, finish,
             t_swap, time.monotonic() - t0)
    return {"model": model_id, "message": message, "finish": finish,
            "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}


def _answered(req: ChatRequest, t0: float) -> dict:
    """The worker's answer to `req`, and then the NPU freed, whether it answered or failed."""
    try:
        return npu.chat(req, t0)
    finally:
        npu.line.release()


def _hear(chunk, language: str) -> str:
    """In the worker process: what Whisper hears in `chunk`, in `language` when given; npu.stt is
    read after ensure_any because a swap may have replaced it."""
    npu.ensure_any()
    kwargs = {"task": Speech2TextTask.TRANSCRIBE}
    if language:
        kwargs["language"] = language
    return npu.stt.generate_all_text(audio_data=np.ascontiguousarray(chunk), **kwargs)


def _queue_error(status: int, message: str, code: str) -> str:
    """The line that tells a client told its place of an error once its turn has come."""
    error = {"status": status, "error": {"message": message, "type": code, "code": code}}
    return f": queue-error {json.dumps(error)}\n\n"


async def _queued(req: ChatRequest):
    """The reply to `req` as server-sent events, after its place in the line while it waits,
    when its place changes and every PLACE_EVERY_S seconds, and 0 at its turn when it waited;
    an error once its turn has come as a queue-error line. It looks at its place every
    PLACE_LOOK_S seconds, taking no thread while it waits; closed while it waits, as when its
    client has gone, it leaves the line. At its turn, its answer is made by _answered in a
    thread started at once, which frees the NPU when the answer is done, even when the reply
    has stopped waiting for it."""
    t0 = time.monotonic()
    ticket = npu.line.take()
    shown, sent = None, 0.0
    try:
        while (place := npu.line.wait(ticket, 0)) is not None:
            if place != shown or time.monotonic() - sent >= PLACE_EVERY_S:
                shown, sent = place, time.monotonic()
                yield f": queue-place {place}\n\n"
            await asyncio.sleep(PLACE_LOOK_S)
    except BaseException:
        npu.line.leave(ticket)
        raise
    try:
        if shown is not None:
            yield ": queue-place 0\n\n"
        answering = asyncio.get_running_loop().run_in_executor(None, _answered, req, t0)
    except BaseException:
        npu.line.release()
        raise
    try:
        answer = await answering
    except ApiError as exc:
        yield _queue_error(exc.status, exc.message, exc.code)
        return
    except Exception:
        log.exception("chat failed after its turn in the line")
        yield _queue_error(500, "internal inference error", "server_error")
        return
    for chunk in _sse(f"chatcmpl-{uuid.uuid4().hex}", int(time.time()), answer["model"], answer["message"],
                      answer["finish"]):
        yield chunk


@app.post("/v1/chat/completions", dependencies=[Depends(require_key)])
def chat_completions(body: dict = Body(...), x_queue_place: str | None = Header(None)):
    req = _chat_request(body)
    if body.get("stream") and x_queue_place == "1":
        return StreamingResponse(_queued(req), media_type="text/event-stream")
    t0 = time.monotonic()
    with npu.line.turn():
        answer = npu.chat(req, t0)

    resp_id, created = f"chatcmpl-{uuid.uuid4().hex}", int(time.time())
    if body.get("stream"):
        return StreamingResponse(_sse(resp_id, created, answer["model"], answer["message"], answer["finish"]),
                                 media_type="text/event-stream")
    return {
        "id": resp_id, "object": "chat.completion", "created": created, "model": answer["model"],
        "choices": [{"index": 0, "message": answer["message"], "finish_reason": answer["finish"]}],
        "usage": {"prompt_tokens": answer["prompt_tokens"], "completion_tokens": answer["completion_tokens"],
                  "total_tokens": answer["prompt_tokens"] + answer["completion_tokens"]},
    }


@app.post("/v1/audio/transcriptions", dependencies=[Depends(require_key)])
def transcriptions(
    file: UploadFile = File(...),
    model: str = Form(""),            # the STT model's id, or empty for it
    language: str = Form(""),
    response_format: str = Form("json"),
    prompt: str = Form(""),           # accepted for compatibility; ignored
    temperature: str = Form(""),      # accepted for compatibility; ignored
):
    if not STT_ENABLED:
        raise ApiError(400, "speech-to-text is not enabled")
    if model and model != STT_ID:
        raise ApiError(404, f"model {model!r} does not transcribe; the transcription model is {STT_ID!r}",
                       "model_not_found")
    if response_format not in ("json", "text", "verbose_json"):
        raise ApiError(400, "response_format must be json, text or verbose_json")

    audio = _decode_audio(file)
    lang = (language or STT_DEFAULT_LANG).strip().lower()

    # Each chunk fits one Whisper window, and takes its own turn at the back of the line, so
    # chat requests come between chunks.
    segments, t0 = [], time.monotonic()
    for start, chunk in _quiet_chunks(audio):
        if len(chunk) < SAMPLE_RATE // 4:   # skip a trailing fragment under 250 ms
            continue
        with npu.line.turn():
            text = npu.hear(chunk, lang)
        text = (text or "").strip()
        if text:
            segments.append({"id": len(segments), "start": start / SAMPLE_RATE,
                             "end": (start + len(chunk)) / SAMPLE_RATE, "text": text})

    full = " ".join(s["text"] for s in segments)
    duration = len(audio) / SAMPLE_RATE
    log.info("stt audio=%.1fs chunks=%d %.1fs", duration, len(segments), time.monotonic() - t0)

    if response_format == "text":
        return PlainTextResponse(full)
    if response_format == "verbose_json":
        return {"task": "transcribe", "language": lang or None, "duration": duration,
                "text": full, "segments": segments}
    return {"text": full}
