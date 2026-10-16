"""Made-up model servers for the backend's tests, answering in the test's own
process through HTTPX's MockTransport; no request leaves it. Each answers as
the reads in dev/READING-LOG.md describe its kind: Ollama (R-002, R-018,
R-021), llama.cpp (R-003, R-019, R-022), and a plain OpenAI-compatible server
(R-006). A made-up Nextcloud answers the token and profile requests of signing
in, as the Nextcloud sign-in of Z's other project expects them answered
(.claude/development-notes/the-backend.md, 2026-10-14).

A server is chosen by the first part of the request's host name, such as
ollama in http://ollama.example.lan:11434.
"""

import asyncio
import json
from urllib.parse import parse_qs

import httpx

KEY = "made-up-server-key"
NEXTCLOUD_CLIENT_ID = "made-up-client"
NEXTCLOUD_CLIENT_SECRET = "made-up-client-secret"


def sse(*chunks: dict) -> bytes:
    """CHUNKS as server-sent events, ending with data: [DONE]."""
    return b"".join(f"data: {json.dumps(c)}\n\n".encode() for c in chunks) + b"data: [DONE]\n\n"


def ndjson(*objects: dict) -> bytes:
    """OBJECTS as lines of JSON."""
    return b"".join(json.dumps(o).encode() + b"\n" for o in objects)


class Trickle(httpx.AsyncByteStream):
    """A streamed reply that sends one piece and then waits until GATE is set,
    which a test of stopping never does."""

    def __init__(self, gate: asyncio.Event):
        self.gate = gate

    async def __aiter__(self):
        yield b'data: {"choices": [{"delta": {"content": "Half"}}]}\n\n'
        await self.gate.wait()
        yield b"data: [DONE]\n\n"


class Halting(httpx.AsyncByteStream):
    """A streamed reply that sends three pieces at once and then waits until
    GATE is set, which a test of stopping never does."""

    def __init__(self, gate: asyncio.Event):
        self.gate = gate

    async def __aiter__(self):
        for piece in ("One", " two", " three"):
            yield b'data: {"choices": [{"delta": {"content": "' + piece.encode() + b'"}}]}\n\n'
        await self.gate.wait()
        yield b"data: [DONE]\n\n"


class FakeServers:
    """The servers, and every request they received, in order."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.gate = asyncio.Event()
        self.nextcloud_codes: dict[str, str] = {}
        self.router_loaded = {"a", "b"}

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
    # and b are loaded; only a loaded model's entry carries its architecture.
    # A chat request loads the model it names, and so does GET /props for a
    # model unless it says autoload=false; /props answers for a loaded model.
    ROUTER_MODELS = {"a": (["text"], 4096), "b": (["text", "image"], 8192), "c": (["text", "image"], 2048)}

    def router(self, request: httpx.Request) -> httpx.Response:
        path, query = request.url.path, request.url.params
        if path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": name, "object": "model", **({"architecture": {"input_modalities": inputs}}
                                                   if name in self.router_loaded else {})}
                for name, (inputs, _) in self.ROUTER_MODELS.items()]})
        if path == "/props" and query.get("model") in self.ROUTER_MODELS:
            name = query["model"]
            if query.get("autoload") != "false":
                self.router_loaded.add(name)
            if name not in self.router_loaded:
                return httpx.Response(400, json={"error": {"message": "model is not loaded"}})
            return httpx.Response(200, json={"default_generation_settings": {"n_ctx": self.ROUTER_MODELS[name][1]}})
        if path == "/v1/chat/completions" and request.method == "POST":
            name = json.loads(request.content)["model"]
            if name not in self.ROUTER_MODELS:
                return httpx.Response(400, json={"error": {"message": "model not found"}})
            self.router_loaded.add(name)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse(
                {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Hi"},
                                                                 "finish_reason": "length"}]}))
        return httpx.Response(404)

    # A plain OpenAI-compatible server, saying nothing of what its models do,
    # that transcribes (R-006).
    def openai(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": "whisper-1", "object": "model", "owned_by": "gateway"},
                {"id": "qwen3-4b", "object": "model", "owned_by": "gateway"},
            ]})
        if request.url.path == "/v1/audio/transcriptions" and request.method == "POST":
            return httpx.Response(200, json={"text": "A made-up transcript."})
        return httpx.Response(404, json={"error": {"message": "not found", "type": "invalid_request_error"}})

    # An OpenAI-compatible server that answers only with the bearer token KEY.
    def locked(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": {"message": "Incorrect API key provided"}})
        return self.openai(request)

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
