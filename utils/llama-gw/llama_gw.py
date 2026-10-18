#!/usr/bin/env python3
"""llama-gw: a gateway in front of llama.cpp's server that keeps a line of requests.

llama.cpp's server, llama-server, listens on this machine alone, at LLAMA_ARG_HOST
and LLAMA_ARG_PORT, or on the UNIX socket LLAMA_ARG_HOST names when it ends in .sock;
the gateway listens on the network and passes every request on to it, and the
server's answer back as it comes.

A request that can make the server load or run a model waits for its turn in a line
of tickets, in the order the requests came, LLAMA_GW_AT_A_TIME of them at once: every
request but a GET, a HEAD or an OPTIONS, and a GET that names a model in its query
without autoload=false, as GET /props?model= does on llama.cpp's router. On a server
started with one model, LLAMA_ARG_MODEL set, a POST that counts tokens, to
/tokenize or /v1/chat/completions/input_tokens, does not wait. Every other request
is passed on at once. The gateway keeps the line in its own process, so it MUST run
with exactly one uvicorn worker.

A streamed request sent with the header X-Queue-Place: 1 is told its place in the
line while it waits, as LMconman's manual describes: a comment line
": queue-place N", N the requests ahead of it, those with a turn included, when N
changes and every PLACE_EVERY_S seconds, then ": queue-place 0" at its turn; the
server's answer follows, and an error status from the server, or no answer, is the
line ": queue-error" and a JSON object of the status and its "error". A request
whose client has gone leaves the line, and the gateway closes its request to the
server for one whose turn has come; either way the turn passes on.

Every request but GET /health and HEAD /health carries one of the keys in the file
LLAMA_ARG_API_KEY_FILE names, as "Authorization: Bearer <key>"; llama-server reads
the same file, and the gateway passes the header on. Prompts, images and audio are
never logged; only methods, paths, statuses and times are.

Configuration comes from the environment; see llama-gw.env.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import secrets
import time
from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

import anyio
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

logging.basicConfig(level=os.environ.get("LLAMA_GW_LOG_LEVEL", "INFO"),
                    format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("llama-gw")


# --------------------------------------------------------------------------- config
def _env(name: str, default: str) -> str:
    return os.environ.get(name, default).strip()


def _read_keys(path: str) -> list[bytes]:
    """The keys in PATH, one on each line, lines starting with # and blank lines
    skipped. Errors name the file, never its content."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line.strip() for line in f.read().splitlines()]
    except OSError as exc:
        raise RuntimeError(f"cannot read the key file {path}: {exc.strerror}") from None
    keys = [line.encode() for line in lines if line and not line.startswith("#")]
    if not keys:
        raise RuntimeError(f"the key file {path} holds no key")
    return keys


KEY_FILE = _env("LLAMA_ARG_API_KEY_FILE", "")
if not KEY_FILE:
    raise RuntimeError("LLAMA_ARG_API_KEY_FILE is not set: llama-gw passes on only requests that carry a key "
                       "from that file, which llama-server reads too")
API_KEYS = _read_keys(KEY_FILE)

UPSTREAM_HOST = _env("LLAMA_ARG_HOST", "127.0.0.1")
UPSTREAM_PORT = int(_env("LLAMA_ARG_PORT", "8080"))
UPSTREAM_SOCKET = UPSTREAM_HOST if UPSTREAM_HOST.endswith(".sock") else None
if UPSTREAM_SOCKET:
    UPSTREAM = "http://llama-server"
elif ":" in UPSTREAM_HOST:
    UPSTREAM = f"http://[{UPSTREAM_HOST}]:{UPSTREAM_PORT}"
else:
    UPSTREAM = f"http://{UPSTREAM_HOST}:{UPSTREAM_PORT}"
ONE_MODEL = _env("LLAMA_ARG_MODEL", "") != ""

AT_A_TIME = int(_env("LLAMA_GW_AT_A_TIME", "1"))
if AT_A_TIME < 1:
    raise RuntimeError("LLAMA_GW_AT_A_TIME is a whole number above 0")
CONNECT_TIMEOUT_S = float(_env("LLAMA_GW_CONNECT_TIMEOUT_S", "10"))
MAX_BODY = int(_env("LLAMA_GW_MAX_BODY_MB", "50")) * 1024 * 1024

PLACE_EVERY_S = 5             # a request told its place is told it at least this often
LOOK_S = 1                    # how often a request waiting untold looks whether its client is there
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
COUNTING = {"/tokenize", "/v1/chat/completions/input_tokens"}
# Headers of a request that are the gateway's own, or of the connection to it.
NOT_PASSED_ON = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
                 "trailers", "transfer-encoding", "upgrade", "host", "content-length", "x-queue-place"}
# Headers of the server's answer that are of the connection to it, or that Uvicorn sets.
NOT_PASSED_BACK = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
                   "trailers", "transfer-encoding", "upgrade", "date", "server"}

# The transport to llama-server, None for HTTPX's own over TCP.
TRANSPORT: httpx.AsyncBaseTransport | None = None


# --------------------------------------------------------------------------- the line
class Line:
    """The order in which requests that take a turn reach the server: each takes a
    ticket, and the oldest ticket waiting has its turn once fewer than at_a_time
    tickets have one. A ticket's place is the number of tickets ahead of it, those
    with a turn included."""

    def __init__(self, at_a_time: int) -> None:
        self.at_a_time = at_a_time
        self._waiting: deque[object] = deque()
        self._turns = 0
        self._changed = asyncio.Event()

    def take(self) -> object:
        """A new ticket, at the back of the line."""
        ticket = object()
        self._waiting.append(ticket)
        return ticket

    def place(self, ticket: object) -> int | None:
        """None once TICKET has its turn, which is then its own until release();
        otherwise its place."""
        if self._turns < self.at_a_time and self._waiting[0] is ticket:
            self._waiting.popleft()
            self._turns += 1
            self._wake()
            return None
        return self._waiting.index(ticket) + self._turns

    async def change(self, timeout: float) -> None:
        """Returns at the line's next change, or after TIMEOUT seconds."""
        changed = self._changed
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(changed.wait(), timeout)

    def leave(self, ticket: object) -> None:
        """Takes TICKET out of the line, if it is still waiting."""
        if ticket in self._waiting:
            self._waiting.remove(ticket)
            self._wake()

    def release(self) -> None:
        """Ends a turn, for the next ticket."""
        self._turns -= 1
        self._wake()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()


line = Line(AT_A_TIME)
client: httpx.AsyncClient | None = None


# --------------------------------------------------------------------------- app
@asynccontextmanager
async def lifespan(_app: FastAPI):
    global client
    transport = TRANSPORT or (httpx.AsyncHTTPTransport(uds=UPSTREAM_SOCKET) if UPSTREAM_SOCKET else None)
    client = httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(None, connect=CONNECT_TIMEOUT_S))
    log.info("passing requests on to %s, %d at a time%s", UPSTREAM_SOCKET or UPSTREAM, AT_A_TIME,
             "; one model, so counting tokens does not wait" if ONE_MODEL else "")
    try:
        yield
    finally:
        await client.aclose()
        client = None


app = FastAPI(title="llama-gw", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def _error(status: int, message: str, kind: str) -> dict:
    """An error as llama-server answers one."""
    return {"error": {"code": status, "message": message, "type": kind}}


def _refused(status: int, message: str, kind: str) -> JSONResponse:
    return JSONResponse(_error(status, message, kind), status_code=status)


def _queue_error(status: int, error: dict) -> bytes:
    """The line that tells a request told its place of an error once its turn has come."""
    return f": queue-error {json.dumps({'status': status, 'error': error})}\n\n".encode()


def _server_error(status: int, raw: bytes) -> dict:
    """The "error" of the server's answer RAW, of STATUS, or one made of its text."""
    with contextlib.suppress(ValueError):
        body = json.loads(raw)
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return body["error"]
    return {"code": status, "message": raw.decode(errors="replace")[:500], "type": "server_error"}


def _has_key(request: Request) -> bool:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    given = token.strip().encode()
    matched = False
    for key in API_KEYS:
        matched |= secrets.compare_digest(given, key)
    return scheme.lower() == "bearer" and matched


def _takes_turn(request: Request) -> bool:
    """Whether REQUEST waits for its turn in the line, as the module describes."""
    if request.method not in SAFE_METHODS:
        return not (ONE_MODEL and request.method == "POST" and request.url.path in COUNTING)
    return request.method == "GET" and "model" in request.query_params \
        and request.query_params.get("autoload") != "false"


def _streamed(body: bytes) -> bool:
    """Whether BODY is a JSON object asking for a stream."""
    with contextlib.suppress(ValueError):
        data = json.loads(body)
        return isinstance(data, dict) and data.get("stream") is True
    return False


def _upstream(request: Request, body: bytes) -> httpx.Request:
    """REQUEST, with BODY, as the gateway sends it on to llama-server."""
    path = request.scope.get("raw_path", request.url.path.encode()).decode("latin-1")
    query = request.scope.get("query_string", b"").decode("latin-1")
    headers = [(name, value) for name, value in request.headers.items() if name.lower() not in NOT_PASSED_ON]
    return client.build_request(request.method, UPSTREAM + path + (f"?{query}" if query else ""),
                                headers=headers, content=body)


class Answer(StreamingResponse):
    """BODY, an async generator, as an answer's body; once the answer has ended,
    however it ends, BODY is closed and END awaited, when given."""

    def __init__(self, body: AsyncGenerator[bytes, None], end: Callable[[], Awaitable[None]] | None = None,
                 **kwargs) -> None:
        super().__init__(body, **kwargs)
        self.generator = body
        self.end = end

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await self.generator.aclose()
                if self.end is not None:
                    await self.end()


async def _raw(response: httpx.Response) -> AsyncGenerator[bytes, None]:
    async for chunk in response.aiter_raw():
        yield chunk


async def _passed(upstream: httpx.Request, label: str, started: float, turn: bool) -> Response:
    """The server's answer to UPSTREAM, passed back as it comes; with TURN, the turn
    ends once the answer has ended, however it ends."""
    try:
        response = await client.send(upstream, stream=True)
    except BaseException as exc:
        if turn:
            line.release()
        if not isinstance(exc, httpx.HTTPError):
            raise
        log.warning("%s: llama-server did not answer: %s", label, type(exc).__name__)
        return _refused(502, "llama-server did not answer", "server_error")
    headers = {name: value for name, value in response.headers.items() if name.lower() not in NOT_PASSED_BACK}

    async def end() -> None:
        if turn:
            line.release()
        await response.aclose()
        log.info("%s %d, %.1f s", label, response.status_code, time.monotonic() - started)

    return Answer(_raw(response), end, status_code=response.status_code, headers=headers)


async def _placed(upstream: httpx.Request, label: str, started: float) -> AsyncGenerator[bytes, None]:
    """The answer to UPSTREAM as server-sent events, after its place in the line
    while it waits, as the module describes. Closed while it waits, it leaves the
    line; closed after, it closes its request to the server and ends its turn."""
    ticket = line.take()
    shown, sent = None, 0.0
    try:
        while (place := line.place(ticket)) is not None:
            if place != shown or time.monotonic() - sent >= PLACE_EVERY_S:
                shown, sent = place, time.monotonic()
                yield f": queue-place {place}\n\n".encode()
            await line.change(max(0.0, sent + PLACE_EVERY_S - time.monotonic()))
    except BaseException:
        line.leave(ticket)
        raise
    waited = time.monotonic() - started
    status = 200
    try:
        if shown is not None:
            yield b": queue-place 0\n\n"
        try:
            response = await client.send(upstream, stream=True)
        except httpx.HTTPError as exc:
            status = 502
            log.warning("%s: llama-server did not answer: %s", label, type(exc).__name__)
            yield _queue_error(502, _error(502, "llama-server did not answer", "server_error"))
            return
        try:
            status = response.status_code
            if status != 200:
                yield _queue_error(status, _server_error(status, await response.aread()))
                return
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            with anyio.CancelScope(shield=True):
                await response.aclose()
    finally:
        line.release()
        log.info("%s %d, waited %.1f s, %.1f s in all", label, status, waited, time.monotonic() - started)


async def _turn(request: Request, label: str) -> bool:
    """Waits, telling no one, for a turn; False, out of the line, once the client
    has gone first."""
    ticket = line.take()
    try:
        while line.place(ticket) is not None:
            await line.change(LOOK_S)
            if await request.is_disconnected():
                line.leave(ticket)
                log.info("%s: the client went while it waited", label)
                return False
    except BaseException:
        line.leave(ticket)
        raise
    return True


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def gateway(request: Request) -> Response:
    started = time.monotonic()
    label = f"{request.method} {request.url.path}"
    if not (request.method in ("GET", "HEAD") and request.url.path == "/health") and not _has_key(request):
        return _refused(401, "Invalid API Key", "authentication_error")
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY:
        return _refused(413, "request body too large", "invalid_request_error")
    body = await request.body()
    if len(body) > MAX_BODY:
        return _refused(413, "request body too large", "invalid_request_error")
    upstream = _upstream(request, body)
    if not _takes_turn(request):
        return await _passed(upstream, label, started, turn=False)
    if request.headers.get("x-queue-place") == "1" and _streamed(body):
        return Answer(_placed(upstream, label, started), media_type="text/event-stream",
                      headers={"Cache-Control": "no-cache"})
    if not await _turn(request, label):
        return Response(status_code=499)
    return await _passed(upstream, label, started, turn=True)
