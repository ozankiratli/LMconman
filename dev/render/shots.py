#!/usr/bin/env python3
"""Screenshots of the interface, to look at rather than read.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py OUT_DIR
    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py --flows OUT_DIR

With --flows, it takes no screenshots, and goes through signing in, out and
up, a first password, and the chat: sending, regenerating, editing, stopping,
retrying, the settings, renaming and deleting, by the page's own controls,
printing each step that passed and stopping at the first that fails.

It rebuilds the scratch database the configuration names, and serves the
application with Uvicorn on 127.0.0.1:8644 within this process, its model
servers the made-up ones of tests/backend/fake_servers.py and four of its
own, answering in this process, so that no request leaves it. It makes two
accounts, and the connections and conversations the screens show, through
the API, and drives the Chromium installed on the machine, headless, with a
profile of its own under OUT_DIR, through its DevTools protocol over a pipe
rather than a port. It writes one PNG per screen, theme and width into
OUT_DIR, and stops the Chromium it started, by its process.

The screens are what each stage of the frontend adds; the device asks for
reduced motion, so that each shot is the screen at rest.
"""

import asyncio
import base64
import json
import os
import queue
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import zlib
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "backend"))

import scratch  # noqa: E402
from fake_servers import FakeServers  # noqa: E402
from lmconman import config as configuration  # noqa: E402
from lmconman.app import create_app  # noqa: E402

PORT = 8644
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "Correct-Horse-42-Battery!"
THEMES = ["dark", "light", "dark-hc", "light-hc"]
SIZES = {"desktop": (1280, 800, False), "phone": (390, 844, True)}
QWEN = "../models/qwen3-4b-Q4_K_M.gguf"

# The replies of the made-up servers below: one with every element a reply can
# be formatted with, and its reasoning; and one of markup and a script's
# address, which must reach the page as text.
REASONING = "The person wants a short trip.\nThree days fits a long weekend.\nKeep the distances gentle."
SHOWCASE = """Here is a plan for **three days** on the coast, with *time to rest* each afternoon.

## Day by day

1. Walk the old harbor, and take the ferry at `10:15`.
2. Rent bikes for the cliff road:
   - bring water
   - start before noon
3. Spend the last morning at the [maritime museum](https://museum.example.lan).

| Day | Distance | Pace |
|:----|---------:|:----:|
| 1 | 6 km | easy |
| 2 | 24 km | steady |
| 3 | 2 km | slow |

A packing check, in Python:

```python
items = ["map", "water", "jacket"]
for item in items:
    print(f"packed {item}")
```
"""
HOSTILE = ('<img src=x onerror="document.title = \'img\'"> <script>document.title = "script"</script> '
           "[a link](javascript:document.title='link') **bold**")


def png(width: int, height: int) -> bytes:
    """A PNG of WIDTH by HEIGHT pixels: a sky above a sea, for the screens'
    images."""
    rows = []
    for y in range(height):
        sea = y > height * 0.6
        rgb = (20, 90 + y // 3, 140 + y // 4) if sea else (110 + y // 2, 170 + y // 3, 230)
        rows.append(b"\x00" + bytes(rgb) * width)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


def wav(seconds: float = 0.5, rate: int = 8000) -> bytes:
    """SECONDS of silence as a WAV file, 16-bit mono at RATE samples a second."""
    frames = b"\x00\x00" * int(seconds * rate)
    form = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    return (b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + form
            + b"data" + struct.pack("<I", len(frames)) + frames)


def chunks(reasoning: str, content: str, size: int = 24) -> list[bytes]:
    """REASONING and then CONTENT as llama.cpp streams them, SIZE characters a
    piece, ending as it ends a reply."""
    pieces = [{"choices": [{"index": 0, "delta": {"reasoning_content": reasoning[i:i + size]}}]}
              for i in range(0, len(reasoning), size)]
    pieces += [{"choices": [{"index": 0, "delta": {"content": content[i:i + size]}}]}
               for i in range(0, len(content), size)]
    pieces.append({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    return [f"data: {json.dumps(piece)}\n\n".encode() for piece in pieces] + [b"data: [DONE]\n\n"]


class Held(httpx.AsyncByteStream):
    """CHUNKS sent a moment apart; when HOLD_AT is given, the chunk at that
    place waits until GATE, a threading.Event, is set."""

    def __init__(self, chunks: list[bytes], hold_at: int | None = None, gate: threading.Event | None = None):
        self.chunks, self.hold_at, self.gate = chunks, hold_at, gate

    async def __aiter__(self):
        for n, chunk in enumerate(self.chunks):
            while n == self.hold_at and not self.gate.is_set():
                await asyncio.sleep(0.05)
            yield chunk
            await asyncio.sleep(0.01)


class ShotServers(FakeServers):
    """The tests' made-up servers, and four more, each llama.cpp with one model
    that reads text alone: on the workstation, planner-8b writes SHOWCASE after
    its reasoning; on the laptop, drafter-4b stops a third of the way until
    RELEASE is set; in the garage, slow-starter-1b waits for RELEASE before its
    first word; and on odd, odd-model answers with HOSTILE."""

    def __init__(self):
        super().__init__()
        self.release = threading.Event()

    def _one_model(self, request: httpx.Request, model: str, stream: Held) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{
                "id": model, "object": "model", "owned_by": "llamacpp",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}}]})
        if request.url.path == "/v1/chat/completions" and request.method == "POST":
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)
        return self.llama(request)

    def workstation(self, request: httpx.Request) -> httpx.Response:
        return self._one_model(request, "planner-8b", Held(chunks(REASONING, SHOWCASE)))

    def laptop(self, request: httpx.Request) -> httpx.Response:
        pieces = chunks("", SHOWCASE)
        return self._one_model(request, "drafter-4b", Held(pieces, len(pieces) // 3, self.release))

    def garage(self, request: httpx.Request) -> httpx.Response:
        return self._one_model(request, "slow-starter-1b", Held(chunks("", "Here it is."), 0, self.release))

    def odd(self, request: httpx.Request) -> httpx.Response:
        return self._one_model(request, "odd-model", Held(chunks("", HOSTILE)))


class Chromium:
    """A headless Chromium, driven over its DevTools pipe: fd 3 takes its
    commands, fd 4 gives its answers and events, each JSON ended by a NUL."""

    def __init__(self, profile: Path):
        commands_read, self.commands = os.pipe()
        self.answers, answers_write = os.pipe()

        def child_fds():
            a, b = os.dup(commands_read), os.dup(answers_write)
            os.dup2(a, 3)
            os.dup2(b, 4)

        binary = shutil.which("chromium") or shutil.which("chromium-browser")
        self.process = subprocess.Popen(
            [binary, "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}",
             "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-gpu",
             "--hide-scrollbars", "--mute-audio", "--use-fake-device-for-media-stream",
             "--use-fake-ui-for-media-stream", "about:blank"],
            pass_fds=(3, 4), preexec_fn=child_fds, start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(commands_read)
        os.close(answers_write)
        self.next_id = 0
        self.inbox: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buffer = b""
        while chunk := os.read(self.answers, 65536):
            buffer += chunk
            while b"\0" in buffer:
                message, buffer = buffer.split(b"\0", 1)
                self.inbox.put(json.loads(message))

    def send(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30):
        """The result of METHOD with PARAMS, in SESSION when given."""
        self.next_id += 1
        message = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        os.write(self.commands, json.dumps(message).encode() + b"\0")
        deadline = time.monotonic() + timeout
        while True:
            answer = self.inbox.get(timeout=max(0.1, deadline - time.monotonic()))
            if answer.get("id") == self.next_id:
                if "error" in answer:
                    raise RuntimeError(f"{method}: {answer['error']}")
                return answer.get("result", {})

    def stop(self):
        """Stops Chromium and the processes it started, its own process group,
        which holds nothing else."""
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.process.pid, sig)
            except ProcessLookupError:
                break
            try:
                self.process.wait(timeout=10)
                time.sleep(0.5)
            except subprocess.TimeoutExpired:
                continue


class Page:
    """One tab of CHROMIUM, at a size and with the device's preferences."""

    def __init__(self, chromium: Chromium):
        self.chromium = chromium
        self.loads = 0
        target = chromium.send("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = chromium.send("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]

    def send(self, method: str, params: dict | None = None):
        return self.chromium.send(method, params, self.session)

    def size(self, width: int, height: int, mobile: bool):
        self.send("Emulation.setDeviceMetricsOverride",
                  {"width": width, "height": height, "deviceScaleFactor": 2 if mobile else 1, "mobile": mobile})

    def prefer(self, scheme: str):
        self.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-color-scheme", "value": scheme},
            {"name": "prefers-reduced-motion", "value": "reduce"}]})

    def evaluate(self, expression: str):
        result = self.send("Runtime.evaluate", {"expression": expression, "awaitPromise": True,
                                                 "returnByValue": True})
        if "exceptionDetails" in result:
            raise RuntimeError(f"{expression}: {result['exceptionDetails']}")
        return result.get("result", {}).get("value")

    def wait_for(self, expression: str, timeout: float = 10):
        deadline = time.monotonic() + timeout
        while not self.evaluate(expression):
            if time.monotonic() > deadline:
                raise TimeoutError(expression)
            time.sleep(0.05)

    def open(self, hash_: str):
        """Loads the page afresh at HASH_, with a query that differs each time
        so that a change of hash alone is a new load too, and waits until the
        page says it is drawn."""
        self.loads += 1
        self.send("Page.navigate", {"url": f"{BASE}/?load={self.loads}{hash_}"})
        self.wait_for(f'location.search === "?load={self.loads}" && document.readyState === "complete"'
                      ' && document.body !== null && document.body.dataset.ready === "true"')

    def cookie(self, name: str, value: str | None):
        self.send("Network.clearBrowserCookies")
        if value:
            self.send("Network.setCookie", {"name": name, "value": value, "url": BASE + "/"})

    def shot(self, path: Path):
        path.write_bytes(base64.b64decode(self.send("Page.captureScreenshot", {"format": "png"})["data"]))

    def choose_files(self, selector: str, paths: list[Path]):
        """Chooses PATHS in the file input SELECTOR finds, as a person would,
        which the input hears as a change."""
        root = self.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
        node = self.send("DOM.querySelector", {"nodeId": root, "selector": selector})["nodeId"]
        self.send("DOM.setFileInputFiles", {"nodeId": node, "files": [str(p) for p in paths]})

    def insecure(self, on: bool):
        """From the next load, the page says it is not a secure context and has
        no media devices, as one served over plain HTTP from another machine;
        or, with ON false, no longer. A script added for new documents runs only
        with the Page domain enabled."""
        if on:
            self.send("Page.enable")
            self.insecure_script = self.send("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(window, 'isSecureContext', { get: () => false });"
                          " Object.defineProperty(Navigator.prototype, 'mediaDevices', { get: () => undefined });"})["identifier"]
        else:
            self.send("Page.removeScriptToEvaluateOnNewDocument", {"identifier": self.insecure_script})


def serve(config, transport: httpx.MockTransport) -> uvicorn.Server:
    """The application, on PORT, in a thread of its own, its requests to model
    servers answered through TRANSPORT."""
    app = create_app(config)
    app.state.server_transport = transport
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server


def set_theme(username: str, theme: str) -> None:
    """Sets USERNAME's theme in the scratch database directly, as its owner, for
    an account that must change its password and may change nothing else."""
    owner = scratch._owner()
    subprocess.run(
        ["psql", "-X", "-w", "-q", "-v", "ON_ERROR_STOP=1", "-h", owner["host"], "-p", str(owner["port"]),
         "-U", owner["user"], "-d", owner["dbname"], "-v", f"theme={theme}", "-v", f"username={username}",
         "-f", "-"],
        input="UPDATE accounts SET theme = :'theme' WHERE username = :'username';\n",
        env={**os.environ, "PGPASSWORD": owner["password"]}, check=True, capture_output=True, text=True)


def account(username: str, admin: httpx.Client | None = None) -> httpx.Client:
    """A client signed in as USERNAME: signed up, or made by ADMIN with a first
    password the account must change."""
    client = httpx.Client(base_url=BASE, headers={"Origin": BASE})
    if admin is None:
        client.post("/api/auth/sign-up", json={"username": username, "password": PASSWORD}).raise_for_status()
    else:
        admin.post("/api/admin/accounts", json={"username": username, "password": PASSWORD}).raise_for_status()
        client.post("/api/auth/sign-in", json={"username": username, "password": PASSWORD}).raise_for_status()
    return client


def flows(page: Page) -> list[str]:
    """Goes through the ways in by the page's own forms, as a person would,
    and checks the motion's timings; the steps that passed, in order. A step
    that fails raises."""
    passed = []
    page.size(1280, 800, False)
    page.prefer("dark")
    fill = ('(selector, value) => { const e = document.querySelector(selector); e.value = value;'
            ' e.dispatchEvent(new Event("input")); }')
    passwords = 'document.querySelectorAll("input[type=password]")'

    page.cookie("unused", None)
    page.open("#/sign-in")
    page.evaluate(f'({fill})("input[autocomplete=username]", "alex"); {passwords}[0].value = "{PASSWORD}";'
                  'document.querySelector("form").requestSubmit()')
    page.wait_for('document.querySelector(".shell") !== null')
    passed.append("alex signs in, and the chat's frame opens")
    page.evaluate('document.querySelector(".sidebar-foot button").click()')
    page.wait_for('document.querySelector(".card-page form") !== null')
    passed.append("alex signs out, and the sign-in card opens")

    page.open("#/sign-up")
    page.evaluate(f'({fill})("input[autocomplete=username]", "Jamie"); {passwords}[0].value = "{PASSWORD}";'
                  f'{passwords}[0].dispatchEvent(new Event("input")); {passwords}[1].value = "{PASSWORD}";'
                  'document.querySelector("form").requestSubmit()')
    page.wait_for('document.querySelector(".shell .who") !== null'
                  ' && document.querySelector(".shell .who").textContent === "jamie"')
    passed.append("jamie signs up, typed in capitals and kept in lowercase, and the chat's frame opens")
    page.evaluate('document.querySelector(".sidebar-foot button").click()')
    page.wait_for('document.querySelector(".card-page form") !== null')

    page.evaluate(f'({fill})("input[autocomplete=username]", "sam"); {passwords}[0].value = "{PASSWORD}";'
                  'document.querySelector("form").requestSubmit()')
    page.wait_for('document.querySelector(".lead") !== null'
                  ' && document.querySelector(".lead").textContent.startsWith("Welcome, sam")')
    passed.append("sam signs in with the first password, and is asked for a password of their own")
    new = "Another-Horse-77-Battery?"
    page.evaluate(f'{passwords}[0].value = "{new}"; {passwords}[0].dispatchEvent(new Event("input"));'
                  f'{passwords}[1].value = "{new}"; document.querySelector("form").requestSubmit()')
    page.wait_for('document.querySelector(".shell") !== null')
    passed.append("sam sets their own password, and the chat's frame opens")

    page.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference"}]})
    page.open("#/chat")
    timing = page.evaluate('getComputedStyle(document.querySelector(".empty")).animationDuration')
    assert timing == "0.6s", timing
    page.prefer("dark")
    page.open("#/chat")
    timing = page.evaluate('getComputedStyle(document.querySelector(".empty")).animationDuration')
    assert timing == "0s", timing
    passed.append("what appears takes 0.6 s, and no time when the device asks for less motion")
    return passed


# The chat ---------------------------------------------------------------------------

def conversation(client: httpx.Client, model_id: int, message: str, file_ids: tuple[int, ...] = ()) -> int:
    """A new conversation of CLIENT's with MODEL_ID, MESSAGE sent in it with
    FILE_IDS attached, and the reply read to its end; its id."""
    made = client.post("/api/conversations", json={"model_id": model_id}).json()["conversation_id"]
    with client.stream("POST", f"/api/conversations/{made}/messages",
                       json={"content": message, "file_ids": list(file_ids)}) as response:
        response.raise_for_status()
        response.read()
    return made


def media(out: Path) -> dict:
    """The files the screens and the flows choose, written into OUT/files: two
    images and a recording."""
    folder = out / "files"
    folder.mkdir(exist_ok=True)
    files = {"image": (folder / "harbor.png", png(320, 240)), "image2": (folder / "lighthouse.png", png(200, 260)),
             "audio": (folder / "note.wav", wav())}
    for path, content in files.values():
        path.write_bytes(content)
    return {key: path for key, (path, _) in files.items()}


def setup_chat(alex: httpx.Client, odd: bool = False) -> dict:
    """ALEX's connections to the made-up servers, checked, with whisper-1 on
    the gateway marked as transcribing and not chatting, and the conversations
    the screens show: "coast", with a formatted reply and its reasoning;
    "failed", whose reply failed; "photo", whose message holds an image; and
    three titled ones changed on earlier days. "models" holds the models' ids by
    name. With ODD, a connection to the server that answers with markup too."""
    hosts = {"workstation": "http://workstation.example.lan:8080/v1", "laptop": "http://laptop.example.lan:8080/v1",
             "garage": "http://garage.example.lan:8080/v1", "pi": "http://llama.example.lan:8080/v1",
             "box": "http://ollama.example.lan:11434", "crash": "http://crash.example.lan/v1",
             "gateway": "http://openai.example.lan/v1"}
    if odd:
        hosts["odd"] = "http://odd.example.lan/v1"
    for name, base_url in hosts.items():
        alex.post("/api/admin/connections", json={"name": name, "base_url": base_url}).raise_for_status()
    alex.post("/api/admin/connections/check-all").raise_for_status()
    models = {m["name"]: m["model_id"] for m in alex.get("/api/models").json()}
    alex.put(f"/api/admin/models/{models['whisper-1']}", json={"chat": False, "speech": True}).raise_for_status()
    image = alex.post("/api/files", params={"name": "harbor.png"}, content=png(320, 240)).json()["file_id"]
    photo = conversation(alex, models[QWEN], "What is in this picture?", (image,))
    for title, days in (("Book list for winter", 9), ("Fix the router config", 2), ("Recipe for lentil soup", 1)):
        made = alex.post("/api/conversations", json={"title": title, "model_id": models["planner-8b"]}).json()
        scratch.owner_query("UPDATE conversations SET updated_at = now() - %s::interval WHERE conversation_id = %s"
                            " RETURNING conversation_id", f"{days} days", made["conversation_id"])
    failed = conversation(alex, models["broken-model"], "Summarize the meeting notes from Tuesday.")
    coast = conversation(alex, models["planner-8b"], "Plan three days on the coast for me, gently paced.")
    return {"models": models, "coast": coast, "failed": failed, "photo": photo}


# Scripts run in the page: choosing a model by its name; writing a message and
# sending it with Enter, or with the Send button; emptying the line the page
# announces each reply's end on, and that line.
CHOOSE = ('(name) => { document.querySelector(".picker-button").click();'
          ' [...document.querySelectorAll(".picker-option")]'
          '.find((o) => o.querySelector(".picker-option-name").textContent === name).click(); }')
ENTER = ('(text) => { const input = document.querySelector(".composer-input"); input.value = text;'
         ' input.dispatchEvent(new Event("input"));'
         ' input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); }')
CLICK_SEND = ('(text) => { const input = document.querySelector(".composer-input"); input.value = text;'
              ' input.dispatchEvent(new Event("input")); document.querySelector(".composer-send").click(); }')
QUIET = 'document.querySelector(".main > [role=status]").textContent = ""'
SAID = 'document.querySelector(".main > [role=status]").textContent'


def chat_screens(page: Page, alex: httpx.Client, servers: ShotServers, ids: dict, files: dict, name,
                 mobile: bool) -> None:
    """The chat's screens, each a PNG at NAME(screen): a conversation, with its
    reasoning unfolded, and with its last message being edited, and the list
    as a drawer on a phone; the model picker open; the settings; deleting; a
    failed reply; a new conversation; a reply waiting for its first word, and
    halfway; a message with an image, and two images being attached; the
    microphone recording; and Transcribe, before and after, with FILES."""
    page.open(f"#/chat/{ids['coast']}")
    page.wait_for('!document.querySelector(".meter").hidden')
    page.shot(name("chat-thread"))
    page.evaluate('document.querySelector(".reasoning summary").click();'
                  ' document.querySelector(".reasoning").scrollIntoView()')
    page.shot(name("chat-reasoning"))
    page.evaluate('[...document.querySelectorAll(".person button")].find((b) => b.textContent === "Edit").click()')
    page.wait_for('!document.querySelector(".edit-bar").hidden')
    page.shot(name("chat-editing"))
    page.evaluate('document.querySelector("[aria-label=\'Stop editing\']").click()')
    if mobile:
        page.evaluate('document.querySelector(".menu").click()')
        page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
        page.shot(name("chat-list"))
        page.evaluate('document.querySelector(".scrim").click()')
    page.evaluate('document.querySelector(".picker-button").click()')
    page.wait_for('!document.querySelector(".picker-panel").hidden')
    page.shot(name("chat-picker"))
    page.evaluate('document.querySelector(".picker-button").click()')
    page.evaluate('document.querySelector("[aria-label=\'Conversation settings\']").click()')
    page.wait_for('document.querySelector("dialog[open]") !== null')
    page.shot(name("chat-settings"))
    page.evaluate('document.querySelector("dialog[open]").close()')
    page.evaluate('document.querySelector(".entry.open [aria-label^=Delete]").click()')
    page.wait_for('document.querySelector("dialog[open] .button-danger") !== null')
    page.shot(name("chat-delete"))
    page.evaluate('document.querySelector("dialog[open]").close()')
    page.open(f"#/chat/{ids['failed']}")
    page.shot(name("chat-failed"))
    page.open("#/chat")
    page.shot(name("chat-new"))
    for model, screen, shown in (("slow-starter-1b", "chat-writing", ".live .writing"),
                                 ("drafter-4b", "chat-streaming", ".live .md")):
        servers.release.clear()
        page.open("#/chat")
        page.evaluate(f"({CHOOSE})({json.dumps(model)})")
        page.evaluate(QUIET)
        page.evaluate(f'({CLICK_SEND})("Write me a short note for the neighbors.")')
        page.wait_for(f'document.querySelector("{shown}") !== null')
        page.shot(name(screen))
        servers.release.set()
        page.wait_for(SAID + ' !== ""')
        newest = alex.get("/api/conversations").json()[0]["conversation_id"]
        alex.delete(f"/api/conversations/{newest}").raise_for_status()
    page.open(f"#/chat/{ids['photo']}")
    page.wait_for('[...document.querySelectorAll(".thumb img")].every((i) => i.complete && i.naturalWidth > 0)')
    page.shot(name("chat-image"))
    page.open("#/chat")
    page.evaluate(f"({CHOOSE})({json.dumps(QWEN)})")
    page.choose_files(".composer-row input[type=file]", [files["image"], files["image2"]])
    page.wait_for('document.querySelectorAll(".attachment").length === 2'
                  ' && document.querySelector(".attachment[aria-busy]") === null')
    page.shot(name("chat-attaching"))
    page.evaluate('for (const button of document.querySelectorAll(".attachment button")) button.click()')
    page.evaluate('document.querySelector(".mic").click()')
    page.wait_for('document.querySelector(".mic.recording") !== null')
    page.shot(name("chat-recording"))
    page.evaluate('document.querySelector("[aria-label=\'Drop the recording\']").click()')
    page.wait_for('document.querySelector(".mic.recording") === null')
    page.open("#/transcribe")
    page.shot(name("transcribe"))
    page.choose_files(".drop input[type=file]", [files["audio"]])
    page.wait_for('!document.querySelector(".transcribe-card .button-main").disabled')
    page.evaluate('document.querySelector(".transcribe-card .button-main").click()')
    page.wait_for('document.querySelector(".transcript-text") !== null')
    page.shot(name("transcribe-done"))


def chat_flows(page: Page, alex: httpx.Client, servers: ShotServers, files: dict) -> Iterator[str]:
    """Goes through the chat by the page's own controls, as a person would,
    with FILES to choose, checking each step against what the backend stored,
    and gives each step as it passes. A step that fails raises."""
    qwen = QWEN

    def reply(script: str) -> str:
        page.evaluate(QUIET)
        page.evaluate(script)
        page.wait_for(SAID + ' !== ""', timeout=15)
        return page.evaluate(SAID)

    def path() -> list[dict]:
        opened = page.evaluate("location.hash").rsplit("/", 1)[1]
        return alex.get(f"/api/conversations/{opened}/messages").json()

    page.size(1280, 800, False)
    page.prefer("dark")
    page.open("#/chat")
    page.evaluate(f"({CHOOSE})({json.dumps(qwen)})")
    assert reply(f'({ENTER})("Hello there\\nSecond line")') == "Reply finished."
    shown = page.evaluate('[location.hash, document.querySelector(".bubble").textContent,'
                          ' document.querySelector(".reply .model-name").textContent,'
                          ' document.querySelector(".reply .md").textContent,'
                          ' document.querySelector(".entry.open").textContent,'
                          ' document.querySelector(".day-label").textContent]')
    assert shown[0].startswith("#/chat/") and shown[1:] == ["Hello there\nSecond line", qwen, "Hello", "Hello there", "Today"], shown
    yield "a message sent with Enter streams its reply under the model's name, and the conversation opens in the list"

    assert reply('document.querySelector("[aria-label=Regenerate]").click()') == "Reply finished."
    assert path()[-1]["versions"] == 2, path()
    yield "Regenerate gives another reply, and keeps the earlier one"

    page.evaluate('[...document.querySelectorAll(".person button")].find((b) => b.textContent === "Edit").click()')
    page.wait_for('!document.querySelector(".edit-bar").hidden'
                  ' && document.querySelector(".composer-input").value === "Hello there\\nSecond line"')
    assert reply(f'({ENTER})("Hello again")') == "Reply finished."
    stored = path()
    assert [m["content"] for m in stored] == ["Hello again", "Hello"] and stored[0]["versions"] == 2, stored
    yield "Edit sends the last message again in its place, as another version"

    page.wait_for('!document.querySelector(".meter").hidden')
    meter = page.evaluate('[document.querySelector(".meter-text").textContent, document.querySelector(".meter").title]')
    assert meter[0].endswith("/ 8.2k") and "of 8,192 tokens" in meter[1], meter
    yield "the meter counts the conversation against the model's window"

    servers.release.clear()
    page.evaluate(f'({CHOOSE})("drafter-4b")')
    page.evaluate(QUIET)
    page.evaluate(f'({ENTER})("Write the long version.")')
    page.wait_for('document.querySelector(".live .md") !== null')
    assert reply('document.querySelector(".composer-send").click()') == "Reply stopped."
    stored = path()
    assert stored[-1]["state"] == "stopped" and stored[-1]["content"] and page.evaluate(
        'document.querySelector(".stopped") !== null'), stored[-1]
    yield "Stop keeps what had arrived, marked as stopped"

    page.evaluate(f'({CHOOSE})("broken-model")')
    assert reply(f'({ENTER})("Try this one.")') == "The reply failed."
    assert page.evaluate('document.querySelector(".band-action").textContent').startswith(
        "The model's server answered with an error (HTTP 500). It said: model crashed")
    page.evaluate(f"({CHOOSE})({json.dumps(qwen)})")
    assert reply('document.querySelector(".band-action button").click()') == "Reply finished."
    assert path()[-1]["content"] == "Hello" and page.evaluate('document.querySelector(".band-action") === null')
    yield "a failed reply is a band with Retry, and Retry with another model answers"

    page.evaluate('document.querySelector("[aria-label=\'Conversation settings\']").click()')
    page.wait_for('document.querySelector("dialog[open]") !== null')
    page.evaluate('{ const d = document.querySelector("dialog[open]"); d.querySelector("textarea").value = "Answer briefly.";'
                  ' d.querySelector("input").value = "0"; d.querySelector(".button-main").click(); }')
    assert page.evaluate('document.querySelector("dialog[open] .problem").textContent') != ""
    page.evaluate('{ const d = document.querySelector("dialog[open]"); d.querySelector("input").value = "256";'
                  ' d.querySelector(".button-main").click(); }')
    page.wait_for('document.querySelector("dialog[open]") === null')
    opened = page.evaluate("location.hash").rsplit("/", 1)[1]
    deadline = time.monotonic() + 5
    while True:
        settings = alex.get(f"/api/conversations/{opened}").json()
        if (settings["system_prompt"], settings["output_limit"]) == ("Answer briefly.", 256):
            break
        assert time.monotonic() < deadline, settings
        time.sleep(0.05)
    yield "the settings refuse an output limit of 0, and keep the prompt and a limit of 256"

    page.evaluate(f'({CHOOSE})("odd-model")')
    assert reply(f'({ENTER})("Say something odd.")') == "Reply finished."
    found = page.evaluate('[document.querySelectorAll(".md img, .md script, .md iframe").length,'
                          ' document.querySelectorAll(".md a").length, document.title,'
                          ' [...document.querySelectorAll(".md")].pop().textContent]')
    assert found[:3] == [0, 0, "LMconman"] and found[3].startswith('<img src=x onerror="document.title'), found
    yield "markup and a script's address in a reply stay text"

    page.evaluate('document.querySelector(".entry.open [aria-label^=Rename]").click()')
    page.evaluate('{ const f = document.querySelector(".entry-input"); f.value = "Greetings";'
                  ' f.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); }')
    page.wait_for('document.querySelector(".entry.open") !== null'
                  ' && document.querySelector(".entry.open").textContent === "Greetings"')
    assert alex.get(f"/api/conversations/{opened}").json()["title"] == "Greetings"
    yield "Rename in the list changes the title"

    page.evaluate('document.querySelector(".entry.open [aria-label^=Delete]").click()')
    page.wait_for('document.querySelector("dialog[open] .button-danger") !== null')
    focused = page.evaluate('document.activeElement.textContent')
    assert focused == "Cancel", focused
    page.evaluate('document.querySelector("dialog[open] .button-danger").click()')
    page.wait_for('location.hash === "#/chat" && document.querySelector(".entry.open") === null')
    gone = alex.get(f"/api/conversations/{opened}")
    assert gone.status_code >= 400 and gone.json()["error"] == "no_such_conversation", gone.text
    yield "Delete asks first, with Cancel holding the focus, and the conversation goes"

    def stored_files() -> list[dict]:
        return alex.get("/api/files").json()

    def eventually(check, what: str):
        deadline = time.monotonic() + 5
        while not check():
            assert time.monotonic() < deadline, what
            time.sleep(0.05)

    def band() -> str:
        return page.evaluate('document.querySelector(".composer .band, .transcribe .band").textContent')

    uploaded = 'document.querySelector(".attachment[aria-busy]") === null'
    page.evaluate(f"({CHOOSE})({json.dumps(qwen)})")
    before = len(stored_files())
    page.choose_files(".composer-row input[type=file]", [files["image"], files["image2"]])
    page.wait_for(f'document.querySelectorAll(".attachment").length === 2 && {uploaded}')
    assert len(stored_files()) == before + 2
    page.evaluate('document.querySelectorAll(".attachment button")[1].click()')
    eventually(lambda: len(stored_files()) == before + 1, "the removed image's file deleted")
    assert reply(f'({ENTER})("What is in this picture?")') == "Reply finished."
    assert [f["name"] for f in path()[0]["files"]] == ["harbor.png"], path()[0]
    widths = page.evaluate('[...document.querySelectorAll(".person .thumb img")].map((i) => i.naturalWidth)')
    assert widths == [320], widths
    yield "two images attached, one removed and its file deleted, and the other sent and shown as a thumbnail"

    page.choose_files(".composer-row input[type=file]", [files["image2"]])
    page.wait_for(f'document.querySelectorAll(".attachment").length === 1 && {uploaded}')
    page.evaluate(f'({CHOOSE})("planner-8b")')
    page.wait_for('document.querySelector("[aria-label=\'Attach images\']").hidden')
    assert reply(f'({ENTER})("")') == "The reply failed."
    assert band() == "This model reads no images. Remove them, or choose a model that reads them.", band()
    assert page.evaluate('document.querySelectorAll(".attachment").length') == 1
    page.evaluate(f"({CHOOSE})({json.dumps(qwen)})")
    assert reply(f'({ENTER})("")') == "Reply finished."
    sent = [m for m in path() if m["role"] == "user"][-1]
    assert sent["content"] == "" and [f["name"] for f in sent["files"]] == ["lighthouse.png"], sent
    yield "an image is refused for a model that reads none and stays in the composer; sent alone to one that reads it"

    before = len(stored_files())
    page.evaluate('document.querySelector(".mic").click()')
    page.wait_for('document.querySelector(".mic.recording") !== null')
    time.sleep(1)
    page.evaluate('document.querySelector(".mic").click()')
    page.wait_for('document.querySelector(".composer-input").value === "A made-up transcript."', timeout=15)
    assert len(stored_files()) == before
    yield "the microphone records, and the dictation is written into the composer and kept nowhere"

    page.insecure(True)
    page.open("#/chat")
    page.evaluate('document.querySelector(".mic").click()')
    assert page.evaluate('document.querySelector(".mic").getAttribute("aria-disabled")') == "true"
    assert band() == "The microphone works only when LMconman is served over HTTPS.", band()
    page.insecure(False)
    yield "on a page that is not secure, the microphone says why it cannot record"

    page.open("#/transcribe")
    before = len(stored_files())
    page.choose_files(".drop input[type=file]", [files["audio"]])
    page.wait_for('!document.querySelector(".transcribe-card .button-main").disabled')
    page.evaluate('document.querySelector(".transcribe-card .button-main").click()')
    page.wait_for('document.querySelector(".transcript-text") !== null')
    transcript = page.evaluate('document.querySelector(".transcript-text").textContent')
    assert transcript == "A made-up transcript."
    kept = stored_files()
    assert len(kept) == before + 2 and {f["kind"] for f in kept[:2]} == {"audio", "transcript"}, kept[:2]
    downloaded = page.evaluate('fetch(document.querySelector(".transcript-actions a").href).then((r) => r.text())')
    assert downloaded == transcript, downloaded
    page.evaluate('[...document.querySelectorAll(".transcript-actions button")].find((b) => b.textContent === "Start a chat").click()')
    page.wait_for(f'location.hash === "#/chat" && document.querySelector(".composer-input").value === "{transcript}"')
    yield "Transcribe keeps the audio and its transcript, downloads the transcript, and starts a chat with it"

    page.open("#/transcribe")
    before = len(stored_files())
    page.choose_files(".drop input[type=file]", [files["audio"]])
    page.evaluate('{ const s = document.querySelector(".transcribe-card select");'
                  ' s.value = [...s.options].find((o) => o.textContent.startsWith("broken-model")).value; }')
    page.evaluate('document.querySelector(".transcribe-card .button-main").click()')
    page.wait_for('document.querySelector(".transcribe .band") !== null')
    assert band() == "The model's server answered with an error (HTTP 500). It said: model crashed", band()
    assert len(stored_files()) == before
    yield "a transcription that fails says why, and keeps nothing"


def main(out: Path, only_flows: bool = False) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scratch.require()
    scratch.rebuild()
    config = configuration.load()
    config = replace(config, server=replace(config.server, public_url=BASE),
                     auth=replace(config.auth, cookie_secure=False))
    cookie = config.auth.cookie_name
    servers = ShotServers()
    server = serve(config, servers.transport())
    chromium = Chromium(out / "chromium-profile")
    print(f"serving on {BASE}; chromium is process {chromium.process.pid}")
    try:
        alex = account("alex")
        sam = account("sam", admin=alex)
        page = Page(chromium)
        files = media(out)
        if only_flows:
            for step in flows(page):
                print("passed:", step)
            setup_chat(alex, odd=True)
            page.cookie(cookie, alex.cookies[cookie])
            for step in chat_flows(page, alex, servers, files):
                print("passed:", step)
            return
        for size, (width, height, mobile) in SIZES.items():
            page.size(width, height, mobile)
            for theme in THEMES:
                page.prefer("light" if theme.startswith("light") else "dark")
                name = lambda screen: out / f"{screen}-{theme}-{size}.png"  # noqa: E731

                page.cookie(cookie, None)
                page.open("")
                page.evaluate(f'localStorage.setItem("lmconman.theme", "{theme}")')
                page.open("#/sign-in")
                page.shot(name("sign-in"))
                page.evaluate('document.querySelector("input[autocomplete=username]").value = "alex";'
                              'document.querySelector("input[type=password]").value = "not-the-password";'
                              'document.querySelector("form").requestSubmit()')
                page.wait_for('document.querySelector(".band") !== null')
                page.shot(name("sign-in-refused"))
                page.open("#/sign-up")
                page.evaluate('const p = document.querySelectorAll("input[type=password]")[0];'
                              'p.value = "Correct-Horse"; p.dispatchEvent(new Event("input"));'
                              'document.querySelector("input[autocomplete=username]").value = "jamie"')
                page.shot(name("sign-up"))

                alex.put("/api/me/theme", json={"theme": theme}).raise_for_status()
                set_theme("sam", theme)
                page.cookie(cookie, sam.cookies[cookie])
                page.open("#/chat")
                page.shot(name("first-password"))
                page.cookie(cookie, alex.cookies[cookie])
                page.open("#/chat")
                page.shot(name("chat-empty"))
                if mobile:
                    page.evaluate('document.querySelector(".menu").click()')
                    page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
                    page.shot(name("chat-drawer"))
        ids = setup_chat(alex)
        page.cookie(cookie, alex.cookies[cookie])
        for size, (width, height, mobile) in SIZES.items():
            page.size(width, height, mobile)
            for theme in THEMES:
                page.prefer("light" if theme.startswith("light") else "dark")
                alex.put("/api/me/theme", json={"theme": theme}).raise_for_status()
                chat_screens(page, alex, servers, ids, files, lambda screen: out / f"{screen}-{theme}-{size}.png", mobile)
        print(f"wrote {len(list(out.glob('*.png')))} screenshots into {out}")
    finally:
        chromium.stop()
        server.should_exit = True


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--flows"]
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    main(Path(arguments[0]), only_flows="--flows" in sys.argv)
