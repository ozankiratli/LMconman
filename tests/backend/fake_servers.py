"""Made-up model servers for the backend's tests, answering in the test's own
process through HTTPX's MockTransport; no request leaves it. Each answers as
the reads in dev/READING-LOG.md describe its kind: Ollama (R-002, R-018,
R-021), llama.cpp (R-003, R-019, R-022), and a plain OpenAI-compatible server
(R-006); one more keeps a line, and says a request's place in it as
lmconman/relay.py describes. A made-up Nextcloud answers the token and profile requests of signing
in, as the Nextcloud sign-in of Z's other project expects them answered
(.claude/development-notes/the-backend.md, 2026-10-14).

A server is chosen by the first part of the request's host name, such as
ollama in http://ollama.example.lan:11434.
"""

import asyncio
import base64
import json
import re
import struct
import zlib
from urllib.parse import parse_qs

import httpx

from lmconman.find_out import CLIP, COLORS, SPEECH

KEY = "made-up-server-key"
NEXTCLOUD_CLIENT_ID = "made-up-client"
NEXTCLOUD_CLIENT_SECRET = "made-up-client-secret"

# What the made-up servers' models make of find_out.CLIP: a transcript with
# two words wrong, one with the first two words alone, and an answer about it.
HEARD_WELL = ("Explain this. A lighthouse stands on the rocks at the harbour entrance. It's lamp turns all night and "
              "ships use the light to find the safe channel into the port.")
HEARD_BADLY = "Explain this."
EXPLAINED = "It describes a lighthouse that guides ships into a harbor at night."

# The made-up vision server's window, in tokens, each token 5 bytes of a
# message's text; and the most bytes of text the made-up hearing server takes.
VISION_WINDOW = 3000
VISION_BYTES_PER_TOKEN = 5
HEARING_LIMIT = 8000


def sse(*chunks: dict) -> bytes:
    """CHUNKS as server-sent events, ending with data: [DONE]."""
    return b"".join(f"data: {json.dumps(c)}\n\n".encode() for c in chunks) + b"data: [DONE]\n\n"


def said(text: str, prompt_tokens: int | None = None) -> httpx.Response:
    """A streamed OpenAI-compatible reply of TEXT, ending with its usage when
    PROMPT_TOKENS is given."""
    usage = [{"object": "chat.completion.chunk", "choices": [],
              "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": 1}}] if prompt_tokens is not None else []
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse(
        {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": "stop"}]},
        *usage))


def text_bytes(body: dict) -> int:
    """The bytes of the text of BODY's messages whose content is text alone."""
    return sum(len(m["content"].encode()) for m in body.get("messages", []) if isinstance(m.get("content"), str))


def picture_color(body: dict) -> str | None:
    """The name, among find_out.COLORS, of the color nearest the first pixel of
    the first PNG among the parts of BODY's messages, or None when there is
    none."""
    for message in body.get("messages", []):
        for part in message["content"] if isinstance(message.get("content"), list) else []:
            url = part.get("image_url", {}).get("url", "") if part.get("type") == "image_url" else ""
            if url.startswith("data:image/png;base64,"):
                data, pos, packed = base64.b64decode(url.split(",", 1)[1]), 8, b""
                while pos < len(data):
                    length, kind = struct.unpack(">I", data[pos:pos + 4])[0], data[pos + 4:pos + 8]
                    if kind == b"IDAT":
                        packed += data[pos + 8:pos + 8 + length]
                    pos += 12 + length
                pixel = zlib.decompress(packed)[1:4]
                return min(COLORS, key=lambda name: sum((a - b) ** 2 for a, b in zip(COLORS[name], pixel)))
    return None


def sent_audio(body: dict) -> bytes | None:
    """The recording of the first input_audio part among BODY's messages, or
    None when there is none."""
    for message in body.get("messages", []):
        for part in message["content"] if isinstance(message.get("content"), list) else []:
            if part.get("type") == "input_audio":
                return base64.b64decode(part["input_audio"]["data"])
    return None


def form_model(request: httpx.Request) -> str | None:
    """The model a transcription REQUEST's form names."""
    found = re.search(rb'name="model"\r\n\r\n([^\r]*)\r\n', request.content)
    return found.group(1).decode() if found else None


def ndjson(*objects: dict) -> bytes:
    """OBJECTS as lines of JSON."""
    return b"".join(json.dumps(o).encode() + b"\n" for o in objects)


class Trickle(httpx.AsyncByteStream):
    """A streamed reply that sends one piece and then waits until GATE is
    set."""

    def __init__(self, gate: asyncio.Event):
        self.gate = gate

    async def __aiter__(self):
        yield b'data: {"choices": [{"delta": {"content": "Half"}}]}\n\n'
        await self.gate.wait()
        yield b"data: [DONE]\n\n"


class Halting(httpx.AsyncByteStream):
    """A streamed reply that sends three pieces at once and then waits until
    GATE is set."""

    def __init__(self, gate: asyncio.Event):
        self.gate = gate

    async def __aiter__(self):
        for piece in ("One", " two", " three"):
            yield b'data: {"choices": [{"delta": {"content": "' + piece.encode() + b'"}}]}\n\n'
        await self.gate.wait()
        yield b"data: [DONE]\n\n"


class Queued(httpx.AsyncByteStream):
    """A streamed reply from a server that keeps a line, in the place lines
    lmconman/relay.py describes: each of PLACES as a line, the first at once
    and each after WAIT seconds, then ENDING, the reply's events or an error
    line."""

    def __init__(self, places: list[int], wait: float, ending: bytes):
        self.places, self.wait, self.ending = places, wait, ending

    async def __aiter__(self):
        for n, place in enumerate(self.places):
            if n:
                await asyncio.sleep(self.wait)
            yield f": queue-place {place}\n\n".encode()
        yield self.ending


class FakeServers:
    """The servers, and every request they received, in order."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.gate = asyncio.Event()
        self.nextcloud_codes: dict[str, str] = {}
        self.router_loaded = {"a", "b"}
        self.router_holds_one = False
        self.router_lists_status = True

    def bodies(self, path: str) -> list[dict]:
        """The JSON bodies of the requests to PATH, in order."""
        return [json.loads(r.content) for r in self.requests if r.url.path == path]

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return getattr(self, request.url.host.split(".")[0])(request)

    def paths(self, host: str) -> list[str]:
        """The paths requested of the server on HOST, in order."""
        return [r.url.path for r in self.requests if r.url.host.startswith(host + ".")]

    # Ollama, with three models: one that chats and reads images, one that only
    # embeds, and one whose details carry no capabilities. It also serves the
    # OpenAI-compatible model list under /v1.
    def ollama(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": name, "object": "model", "owned_by": "library"}
                for name in ("gemma4", "nomic-embed-text", "old-model")]})
        if path == "/api/version":
            return httpx.Response(200, json={"version": "0.12.6"})
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": "gemma4", "model": "gemma4", "details": {"family": "gemma4"}},
                {"name": "nomic-embed-text", "model": "nomic-embed-text", "details": {}},
                {"name": "old-model", "model": "old-model", "details": {}},
            ]})
        if path == "/api/chat" and request.method == "POST":
            if json.loads(request.content)["model"] == "old-model":
                return httpx.Response(200, content=ndjson(
                    {"model": "old-model", "message": {"role": "assistant", "content": "Par"}, "done": False},
                    {"error": "an error was encountered while running the model"}))
            return httpx.Response(200, content=ndjson(
                {"model": "gemma4", "message": {"role": "assistant", "content": "", "thinking": "Thinking."},
                 "done": False},
                {"model": "gemma4", "message": {"role": "assistant", "content": "Hi"}, "done": False},
                {"model": "gemma4", "message": {"role": "assistant", "content": " there"}, "done": False},
                {"model": "gemma4", "message": {"role": "assistant", "content": ""}, "done": True,
                 "done_reason": "stop", "prompt_eval_count": 20, "eval_count": 3}))
        if path == "/api/show" and request.method == "POST":
            name = json.loads(request.content)["model"]
            capabilities = {"gemma4": ["completion", "thinking", "vision"],
                            "nomic-embed-text": ["embedding"]}.get(name)
            body = {"model_info": {"general.architecture": "gemma4", "gemma4.context_length": 131072}}
            if capabilities is not None:
                body["capabilities"] = capabilities
            return httpx.Response(200, json=body)
        return httpx.Response(404, json={"error": "not found"})

    # llama.cpp started with one model, which reads images, under /v1. It counts
    # a chat request as 100 tokens and 10 for each message, which no estimate
    # gives for the tests' messages.
    def llama(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/chat/completions/input_tokens" and request.method == "POST":
            messages = json.loads(request.content)["messages"]
            return httpx.Response(200, json={"object": "response.input_tokens", "input_tokens": 100 + 10 * len(messages)})
        if path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{
                "id": "../models/qwen3-4b-Q4_K_M.gguf", "object": "model", "owned_by": "llamacpp",
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                "meta": {"n_ctx_train": 131072},
            }]})
        if path == "/props":
            return httpx.Response(200, json={"default_generation_settings": {"id": 0, "n_ctx": 8192},
                                             "total_slots": 1})
        if path == "/v1/chat/completions" and request.method == "POST":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse(
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"role": "assistant"}}]},
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Hel"}}]},
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "lo"},
                                                                 "finish_reason": "stop"}]},
                {"object": "chat.completion.chunk", "choices": [],
                 "usage": {"prompt_tokens": 12, "completion_tokens": 2, "total_tokens": 14}}))
        return httpx.Response(404, text="File Not Found")

    # llama.cpp with one model whose replies carry its reasoning first, in
    # reasoning_content (R-022).
    def thinker(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": "thinking-model", "object": "model"}]})
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse(
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"reasoning_content": "Plan"}}]},
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"reasoning_content": " it."}}]},
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Done"},
                                                                 "finish_reason": "stop"}]}))
        return httpx.Response(404, text="File Not Found")

    # An OpenAI-compatible server whose one model fails every chat and every
    # transcription.
    def crash(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": "broken-model", "object": "model"}]})
        if request.url.path in ("/v1/chat/completions", "/v1/audio/transcriptions"):
            return httpx.Response(500, json={"error": {"message": "model crashed", "type": "server_error"}})
        return httpx.Response(404)

    # An OpenAI-compatible server whose replies send one piece and then wait.
    def trickle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": "slow-model", "object": "model"}]})
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Trickle(self.gate))
        return httpx.Response(404)

    # An OpenAI-compatible server whose reply sends three pieces at once and then
    # waits.
    def halting(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": "halting-model", "object": "model"}]})
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Halting(self.gate))
        return httpx.Response(404)

    # llama.cpp started as a router (R-031), serving three models, of which a
    # and b are loaded. GET /v1/models and GET /models give the same list, each
    # model with its status's value, loaded or unloaded, and an architecture,
    # and a loaded one with its meta, as Z's router answered on 2026-10-18. A
    # chat request loads the model it names, and so does GET /props for a model
    # unless it says autoload=false. What an unloaded model's architecture
    # holds, and what /props answers for it, the reads leave open; here they
    # are text alone, and a window of UNLOADED_WINDOW, which are not the
    # model's. While router_holds_one is set, loading a model unloads the
    # others, as on a server with room for one model; while router_lists_status
    # is not, GET /models is not served.
    ROUTER_MODELS = {"a": (["text"], 4096), "b": (["text", "image"], 8192), "c": (["text", "image"], 2048)}
    UNLOADED_WINDOW = 1024

    def _router_load(self, name: str) -> None:
        if self.router_holds_one:
            self.router_loaded = set()
        self.router_loaded.add(name)

    def _router_entry(self, name: str, inputs: list[str]) -> dict:
        loaded = name in self.router_loaded
        return {"id": name, "object": "model", "status": {"value": "loaded" if loaded else "unloaded"},
                "architecture": {"input_modalities": inputs if loaded else ["text"]},
                **({"meta": {"n_ctx_train": 32768}} if loaded else {})}

    def router(self, request: httpx.Request) -> httpx.Response:
        path, query = request.url.path, request.url.params
        if path == "/v1/models" or (path == "/models" and self.router_lists_status):
            return httpx.Response(200, json={"object": "list", "data": [
                self._router_entry(name, inputs) for name, (inputs, _) in self.ROUTER_MODELS.items()]})
        if path == "/props" and query.get("model") in self.ROUTER_MODELS:
            name = query["model"]
            if query.get("autoload") != "false":
                self._router_load(name)
            window = self.ROUTER_MODELS[name][1] if name in self.router_loaded else self.UNLOADED_WINDOW
            return httpx.Response(200, json={"default_generation_settings": {"n_ctx": window}})
        if path == "/v1/chat/completions" and request.method == "POST":
            body = json.loads(request.content)
            name = body["model"]
            if name not in self.ROUTER_MODELS:
                return httpx.Response(400, json={"error": {"message": "model not found"}})
            self._router_load(name)
            seen = picture_color(body) if "image" in self.ROUTER_MODELS[name][0] else None
            return said(seen or "Hi")
        return httpx.Response(404)

    # A plain OpenAI-compatible server, saying nothing of what its models do:
    # sees names the color of a picture it is sent, and blind drops the
    # picture and says Hi, as to anything. Both have a window of VISION_WINDOW
    # tokens, refuse a request whose text with its reply of one token is
    # longer, and give its tokens in the usage.
    def vision(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": "sees", "object": "model"}, {"id": "blind", "object": "model"}]})
        if request.url.path == "/v1/chat/completions" and request.method == "POST":
            body = json.loads(request.content)
            tokens = -(-text_bytes(body) // VISION_BYTES_PER_TOKEN)
            if tokens + 1 > VISION_WINDOW:
                return httpx.Response(400, json={"error": {
                    "code": 400, "type": "exceed_context_size_error",
                    "message": f"request ({tokens} tokens) exceeds the available context size ({VISION_WINDOW} tokens)"}})
            seen = picture_color(body) if body["model"] == "sees" else None
            return said(f"{seen.capitalize()}." if seen else "Hi", tokens)
        return httpx.Response(404)

    # A plain OpenAI-compatible server whose chat refuses every request,
    # saying nothing of what its models do, that transcribes (R-006): any
    # recording as A made-up transcript, and find_out.CLIP, by whisper-1, with
    # two words wrong, and by qwen3-4b, its first two words alone. Like
    # hailo-gw, it names the models it has loaded in GET /healthz, both, in the
    # shape Z's hailo-gw answered on 2026-10-18.
    def openai(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": "whisper-1", "object": "model", "owned_by": "gateway"},
                {"id": "qwen3-4b", "object": "model", "owned_by": "gateway"},
            ]})
        if request.url.path == "/healthz":
            return httpx.Response(200, json={"status": "ok", "loaded": ["qwen3-4b", "whisper-1"],
                                             "default": "qwen3-4b"})
        if request.url.path == "/v1/audio/transcriptions" and request.method == "POST":
            if CLIP.read_bytes() not in request.content:
                return httpx.Response(200, json={"text": "A made-up transcript."})
            return httpx.Response(200, json={"text": HEARD_WELL if form_model(request) == "whisper-1" else HEARD_BADLY})
        return httpx.Response(404, json={"error": {"message": "not found", "type": "invalid_request_error"}})

    # A plain OpenAI-compatible server, saying nothing of what its models do,
    # whose models are sent find_out.CLIP in a chat: hears answers about it,
    # echoes gives back its words, deaf refuses the audio part, and ignores
    # drops it. Each says Hi to anything else, with no usage, and refuses text
    # longer than HEARING_LIMIT bytes.
    def hearing(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": "hears", "object": "model"}, {"id": "echoes", "object": "model"},
                {"id": "deaf", "object": "model"}, {"id": "ignores", "object": "model"}]})
        if request.url.path == "/v1/chat/completions" and request.method == "POST":
            body = json.loads(request.content)
            if text_bytes(body) > HEARING_LIMIT:
                return httpx.Response(400, json={"error": {"message": "prompt too long"}})
            if sent_audio(body) != CLIP.read_bytes() or body["model"] == "ignores":
                return said("Hi")
            if body["model"] == "deaf":
                return httpx.Response(400, json={"error": {"message": "unsupported content part 'input_audio'"}})
            return said(EXPLAINED if body["model"] == "hears" else SPEECH)
        return httpx.Response(404)

    # A plain OpenAI-compatible server whose models say Hi to any chat: endless
    # takes text of any length, and fragile fails with a server error past
    # 1000 bytes of it.
    def boundless(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": "endless", "object": "model"}, {"id": "fragile", "object": "model"}]})
        if request.url.path == "/v1/chat/completions" and request.method == "POST":
            body = json.loads(request.content)
            if body["model"] == "fragile" and text_bytes(body) > 1000:
                return httpx.Response(500, json={"error": {"message": "out of memory"}})
            return said("Hi")
        return httpx.Response(404)

    # An OpenAI-compatible server that answers only with the bearer token KEY.
    def locked(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": {"message": "Incorrect API key provided"}})
        return self.openai(request)

    # An OpenAI-compatible server that keeps a line, as LMconman's place lines
    # say: its request for queued-model waits two places, then is answered;
    # its request for refused-model waits one, then fails at its turn.
    def queued(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": "queued-model", "object": "model"},
                                                                        {"id": "refused-model", "object": "model"}]})
        if request.url.path == "/v1/chat/completions":
            if json.loads(request.content)["model"] == "refused-model":
                error = {"status": 400, "error": {"message": "prompt is too long", "code": "context_length_exceeded"}}
                stream = Queued([1, 0], 0, f": queue-error {json.dumps(error)}\n\n".encode())
            else:
                stream = Queued([2, 1, 0], 0, sse({"object": "chat.completion.chunk",
                                                   "choices": [{"index": 0, "delta": {"content": "Your turn"},
                                                                "finish_reason": "stop"}]}))
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)
        return httpx.Response(404)

    def down(self, request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def slow(self, request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    # A web server that is not a model server.
    def web(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body>It works</body></html>",
                              headers={"content-type": "text/html"})

    def nextcloud_code(self, user: str) -> str:
        """A code for the Nextcloud user USER, as Nextcloud's authorize page
        gives one on its way back; it can be exchanged once."""
        code = f"code-{len(self.nextcloud_codes)}-{user}"
        self.nextcloud_codes[code] = user
        return code

    # Nextcloud: a code exchanged once for a token, given only to the made-up
    # client; and the token's user, given only with OCS-APIRequest: true,
    # without which it answers with a page and 401.
    def nextcloud(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/apps/oauth2/api/v1/token" and request.method == "POST":
            form = parse_qs(request.content.decode())
            given = {name: values[0] for name, values in form.items()}
            user = self.nextcloud_codes.pop(given.get("code", ""), None)
            if (user is None or given.get("grant_type") != "authorization_code" or not given.get("redirect_uri")
                    or given.get("client_id") != NEXTCLOUD_CLIENT_ID
                    or given.get("client_secret") != NEXTCLOUD_CLIENT_SECRET):
                return httpx.Response(400)
            return httpx.Response(200, json={"access_token": f"token-{user}", "token_type": "Bearer"})
        if request.url.path == "/ocs/v2.php/cloud/user" and request.method == "GET":
            bearer = request.headers.get("authorization", "")
            if request.headers.get("ocs-apirequest") != "true" or not bearer.startswith("Bearer token-"):
                return httpx.Response(401, text="<html><body>Unauthorized</body></html>",
                                      headers={"content-type": "text/html"})
            return httpx.Response(200, json={"ocs": {"data": {"id": bearer.removeprefix("Bearer token-")}}})
        return httpx.Response(404)

    # A server whose model list has an entry with no id.
    def broken(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"object": "model"}]})
        return httpx.Response(404)
