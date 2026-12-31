#!/usr/bin/env python3
"""Screenshots of the interface, to look at rather than read.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py OUT_DIR
    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py --flows OUT_DIR

With --flows, it takes no screenshots, and goes through signing in, out and
up, a first password, and the chat: sending, the picker's marks, the picker on a phone, regenerating,
editing, stopping, leaving a reply and coming back to it, retrying, the settings,
with the theme buttons in them on a phone, renaming,
exporting, deleting and importing, images and speech, one's files, the list on a phone, and
a reply's place in a line; then
signing in through Nextcloud, the light and dark button, profile settings and
administration, by the page's own controls, printing each step that passed
and stopping at the first that fails.

It rebuilds the scratch database the configuration names, and serves the
application with Uvicorn on 127.0.0.1:8644 within this process, with
Nextcloud sign-in on, its model servers and Nextcloud the made-up ones of
tests/backend/fake_servers.py and four of its own, answering in this process,
so that no request leaves it; Nextcloud's authorize page is served beside the
application, and reached as localhost, another site than 127.0.0.1 to the
browser, as a real Nextcloud is. It makes two
accounts, and the connections and conversations the screens show, through
the API, and drives the Chromium installed on the machine, headless, with a
profile of its own under OUT_DIR, emptied first, so that a run starts with
nothing a run before it left in the browser, through its DevTools protocol
over a pipe rather than a port. It writes one PNG per screen, theme and width into
OUT_DIR, and stops the Chromium it started, by its process.

The screens are what each stage of the frontend adds; the device asks for
reduced motion, so that each shot is the screen at rest.
"""

import asyncio
import base64
import json
import os
import queue
import re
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
from datetime import datetime, timezone
from pathlib import Path
from html import escape, unescape
from urllib.parse import urlencode

import httpx
import uvicorn
from starlette.responses import HTMLResponse
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "backend"))

import scratch  # noqa: E402
from fake_servers import KEY, NEXTCLOUD_CLIENT_ID, NEXTCLOUD_CLIENT_SECRET, FakeServers  # noqa: E402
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
    first word; and on odd, odd-model answers with HOSTILE. The tests' server
    that keeps a line holds queued-model's request two places from its turn
    until RELEASE is set. Nextcloud's authorize page signs in NEXTCLOUD_USER,
    or refuses while NEXTCLOUD_DENIES is set."""

    def __init__(self):
        super().__init__()
        self.release = threading.Event()
        self.nextcloud_user = "nc-alex"
        self.nextcloud_denies = False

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

    def queued(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/chat/completions" and json.loads(request.content)["model"] == "queued-model":
            places = [f": queue-place {n}\n\n".encode() for n in (2, 1, 0)]
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  stream=Held(places + chunks("", "Your turn."), 1, self.release))
        return super().queued(request)


class Chromium:
    """A headless Chromium, driven over its DevTools pipe: fd 3 takes its
    commands, fd 4 gives its answers and events, each JSON ended by a NUL. It
    says it has a mouse, which headless Chromium otherwise does not, and
    Page.size makes a phone's size a touch screen."""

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
             "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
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
        """The tab at WIDTH by HEIGHT; with MOBILE, a phone's screen, touched
        rather than pointed at."""
        self.send("Emulation.setDeviceMetricsOverride",
                  {"width": width, "height": height, "deviceScaleFactor": 2 if mobile else 1, "mobile": mobile})
        self.send("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5} if mobile else {"enabled": False})

    def point(self, selector: str):
        """Moves the mouse to the middle of the first element SELECTOR finds,
        or, with None, to the window's top left corner."""
        x, y = (0, 0) if selector is None else self.evaluate(
            f'(() => {{ const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect();'
            ' return [r.x + r.width / 2, r.y + r.height / 2]; })()')
        self.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})

    def drag(self, start: tuple, end: tuple):
        """Presses the mouse at START, moves it to END, and lets it go there;
        with the two the same, a click."""
        for kind, (x, y) in (("mouseMoved", start), ("mousePressed", start), ("mouseMoved", end), ("mouseReleased", end)):
            self.send("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "none" if kind == "mouseMoved" and start == end else "left",
                                                   "buttons": 0 if kind == "mouseReleased" else 1, "clickCount": 1})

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

    def save_downloads(self, folder: Path):
        """Saves what the page downloads into FOLDER, emptied first, under the
        names the page gives."""
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        self.chromium.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(folder)})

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


def serve(config, servers: ShotServers) -> uvicorn.Server:
    """The application, on PORT, in a thread of its own, its requests to model
    servers and to Nextcloud answered by SERVERS, and Nextcloud's authorize
    page served beside it, at /made-up-nextcloud/authorize: a page of its own,
    which sends the browser on to the redirect address at once, with the
    state and a code for SERVERS.nextcloud_user, or with error=access_denied
    while SERVERS.nextcloud_denies is set. The browser leaves from that page,
    as it leaves from a real Nextcloud's."""
    app = create_app(config)
    app.state.server_transport = servers.transport()

    async def authorize(request):
        back = {"state": request.query_params["state"]}
        if servers.nextcloud_denies:
            back["error"] = "access_denied"
        else:
            back["code"] = servers.nextcloud_code(servers.nextcloud_user)
        target = escape(f"{request.query_params['redirect_uri']}?{urlencode(back)}")
        return HTMLResponse('<!doctype html><meta charset="utf-8"><title>Made-up Nextcloud</title>'
                            f'<meta http-equiv="refresh" content="0; url={target}">')

    app.router.routes.insert(0, Route("/made-up-nextcloud/authorize", authorize))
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


def own_server(client: httpx.Client, name: str) -> None:
    """A connection of CLIENT's own, named NAME, to the made-up llama.cpp
    server, checked."""
    made = client.post("/api/own/connections", json={"name": name, "base_url": "http://llama.example.lan:8080/v1"})
    made.raise_for_status()
    client.post(f"/api/connections/{made.json()['connection_id']}/check").raise_for_status()


def signed_in(username: str, password: str) -> httpx.Client:
    """A client signed in as USERNAME with PASSWORD."""
    client = httpx.Client(base_url=BASE, headers={"Origin": BASE})
    client.post("/api/auth/sign-in", json={"username": username, "password": password}).raise_for_status()
    return client


def eventually(check, what: str, seconds: float = 5) -> None:
    """Waits until CHECK() is true, raising with WHAT after SECONDS."""
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, what
        time.sleep(0.05)


def connect_nextcloud(client: httpx.Client, servers: ShotServers, user: str) -> None:
    """Connects CLIENT's account to the Nextcloud user USER, by the trip to the
    made-up Nextcloud and back that a browser makes: the start, the made-up
    authorize page, the address its refresh names, and the connection."""
    servers.nextcloud_user = user
    start = client.get("/auth/nextcloud", params={"link": "1"})
    page = client.get(start.headers["location"]).text
    client.get(unescape(re.search(r'url=([^"]+)"', page).group(1)))
    client.post("/api/me/nextcloud").raise_for_status()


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


# The questions of the conversation long_chat makes.
LONG = ["When does the ferry leave?", "And the museum's hours?", "Where can I rent a bike?", "Can bikes go on the ferry?"]


def long_chat(client: httpx.Client, model_id: int) -> int:
    """A conversation of CLIENT's titled Long one, LONG's questions sent in it
    one after another, each answered; its id."""
    made = conversation(client, model_id, LONG[0])
    for question in LONG[1:]:
        last = client.get(f"/api/conversations/{made}/messages").json()[-1]["message_id"]
        client.post(f"/api/conversations/{made}/messages", json={"content": question, "parent_id": last}).raise_for_status()
    client.put(f"/api/conversations/{made}/title", json={"title": "Long one"}).raise_for_status()
    return made


def searched_chats(client: httpx.Client, model_id: int) -> tuple[int, int]:
    """Two conversations of CLIENT's to search: Birds, whose first message
    speaks of a kestrel far down and was then edited to speak of a heron; and
    Kestrel notes, changed last, which speaks of one too; their ids."""
    first = conversation(client, model_id, "Things seen this week:\n" + "a sparrow\n" * 80 + "and a kestrel over the barn\n"
                         + "a sparrow\n" * 40)
    client.post(f"/api/conversations/{first}/messages", json={"content": "And a heron?"}).raise_for_status()
    client.put(f"/api/conversations/{first}/title", json={"title": "Birds"}).raise_for_status()
    second = conversation(client, model_id, "Was that a kestrel by the lagoon?")
    client.put(f"/api/conversations/{second}/title", json={"title": "Kestrel notes"}).raise_for_status()
    return first, second


def band_text(page: "Page") -> str:
    """What the band over the composer says."""
    return page.evaluate('document.querySelector(".composer .band").textContent')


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
    alex.put(f"/api/models/{models['whisper-1']}", json={"chat": False, "speech": True}).raise_for_status()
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
    """The chat's screens, each a PNG at NAME(screen): a conversation, with a
    row of the list pointed at on a desktop, with its reasoning unfolded, and
    with its last message being edited, and the list as a drawer on a phone; the model picker open; the settings; deleting;
    exporting, and choosing messages and chats to export; a failed reply; a new conversation; the search, and a message picked in it; a reply waiting for its first word, and
    halfway; a reply going on while a new conversation is open, its conversation marked in the list;
    a reply waiting in a server's line; a message with an image, deleting its conversation, and a message whose image was deleted; two images being attached; the
    microphone recording; and Transcribe, before and after, with FILES."""
    page.open(f"#/chat/{ids['coast']}")
    page.wait_for('!document.querySelector(".meter").hidden')
    page.shot(name("chat-thread"))
    if not mobile:
        page.point(".entry:not(.open)")
        page.wait_for('getComputedStyle(document.querySelector(".entry:not(.open) .entry-actions")).opacity === "1"')
        page.shot(name("chat-hover"))
        page.point(None)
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
        page.evaluate('document.querySelector(".sidebar-close").click()')
    page.evaluate('document.querySelector(".picker-button").click()')
    page.wait_for('!document.querySelector(".picker-panel").hidden'
                  ' && document.querySelector(".picker-loaded:not([hidden])") !== null')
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
    page.evaluate('document.querySelector(".entry.open [aria-label^=Export]").click()')
    page.wait_for('document.querySelector("dialog[open] input[value=json]") !== null')
    page.shot(name("chat-export"))
    page.evaluate('document.querySelector("dialog[open]").close()')
    long = long_chat(alex, ids["models"][QWEN])
    page.open(f"#/chat/{long}")
    for label, words, screen in (("Choose messages", "ferry", "chat-choose-messages"), ("Choose chats", "", "chat-choose-chats")):
        page.evaluate('document.querySelector(".entry.open [aria-label^=Export]").click()')
        page.wait_for('document.querySelector("dialog[open] .section-actions") !== null')
        page.evaluate(f'[...document.querySelectorAll("dialog[open] .section-actions button")].find((b) => b.textContent === "{label}").click()')
        page.wait_for('document.querySelector("dialog[open] .pick-list li") !== null')
        page.evaluate(f'{{ const i = document.querySelector("dialog[open] input[type=search]"); i.value = "{words}"; i.dispatchEvent(new Event("input"));'
                      ' document.querySelector("dialog[open] .pick-list li:not([hidden]) input").click(); }')
        page.shot(name(screen))
        page.evaluate('document.querySelector("dialog[open]").close()')
        page.wait_for('document.querySelector("dialog[open]") === null')
    alex.delete(f"/api/conversations/{long}").raise_for_status()
    page.open(f"#/chat/{ids['failed']}")
    page.shot(name("chat-failed"))
    page.open("#/chat")
    page.shot(name("chat-new"))
    birds = searched_chats(alex, ids["models"][QWEN])
    page.open(f"#/chat/{birds[1]}")
    if mobile:
        page.evaluate('document.querySelector(".menu").click()')
        page.evaluate('document.querySelector(".search-link").click()')
    page.evaluate('{ const i = document.querySelector(".finder input"); i.focus(); i.value = "kestrel"; i.dispatchEvent(new Event("input")); }')
    page.wait_for('document.querySelector(".finder-hit") !== null')
    page.shot(name("chat-search"))
    page.evaluate('[...document.querySelectorAll(".finder-hit")].pop().click()')
    page.wait_for('document.querySelector(".message.found") !== null')
    page.shot(name("chat-search-found"))
    for bird in birds:
        alex.delete(f"/api/conversations/{bird}").raise_for_status()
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
    servers.release.clear()
    page.open("#/chat")
    page.evaluate(f'({CHOOSE})("drafter-4b")')
    page.evaluate(f'({CLICK_SEND})("Write me a short note for the neighbors.")')
    page.wait_for('document.querySelector(".live .md") !== null')
    page.evaluate('document.querySelector(".new-chat").click()')
    page.wait_for('location.hash === "#/chat" && document.querySelector(".entry-replying") !== null')
    if mobile:
        page.evaluate('document.querySelector(".menu").click()')
        page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
    page.shot(name("chat-replying"))
    if mobile:
        page.evaluate('document.querySelector(".sidebar-close").click()')
    servers.release.set()
    page.wait_for('document.querySelector(".entry-replying") === null')
    alex.delete(f"/api/conversations/{alex.get('/api/conversations').json()[0]['conversation_id']}").raise_for_status()
    lined = alex.post("/api/admin/connections", json={"name": "line", "base_url": "http://queued.example.lan/v1"})
    lined.raise_for_status()
    alex.post(f"/api/connections/{lined.json()['connection_id']}/check").raise_for_status()
    servers.release.clear()
    page.open("#/chat")
    page.evaluate(f'({CHOOSE})("queued-model")')
    page.evaluate(QUIET)
    page.evaluate(f'({CLICK_SEND})("Am I in line?")')
    page.wait_for('document.querySelector(".live .in-line")?.textContent === "In line, 2 ahead"')
    page.shot(name("chat-in-line"))
    servers.release.set()
    page.wait_for(SAID + ' !== ""')
    alex.delete(f"/api/conversations/{alex.get('/api/conversations').json()[0]['conversation_id']}").raise_for_status()
    alex.delete(f"/api/connections/{lined.json()['connection_id']}").raise_for_status()
    page.open(f"#/chat/{ids['photo']}")
    page.wait_for('[...document.querySelectorAll(".thumb img")].every((i) => i.complete && i.naturalWidth > 0)')
    page.shot(name("chat-image"))
    page.evaluate('document.querySelector(".entry.open [aria-label^=Delete]").click()')
    page.wait_for('document.querySelector("dialog[open] .choice") !== null')
    page.shot(name("chat-delete-files"))
    page.evaluate('document.querySelector("dialog[open]").close()')
    lost = alex.post("/api/files", params={"name": "lost.png"}, content=png(80, 60)).json()["file_id"]
    emptied = conversation(alex, ids["models"][QWEN], "", (lost,))
    alex.delete(f"/api/files/{lost}").raise_for_status()
    page.open(f"#/chat/{emptied}")
    page.wait_for('document.querySelector(".image-deleted") !== null')
    page.shot(name("chat-image-deleted"))
    alex.delete(f"/api/conversations/{emptied}").raise_for_status()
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


def settings_flows(page: Page, cookie: str, servers: ShotServers) -> Iterator[str]:
    """Goes through profile settings and administration by the page's own
    controls, as alex, then deletes jamie's account as jamie, checking each step
    against what the backend stored, and what reached the made-up SERVERS, and
    gives each step as it passes. A step that fails raises."""
    page.cookie(cookie, signed_in("alex", PASSWORD).cookies[cookie])
    alex = signed_in("alex", PASSWORD)
    click ='(text) => [...document.querySelectorAll("button, a")].find((b) => b.textContent.trim() === text).click()'
    fill = '(label, value) => { const l = [...document.querySelectorAll("label")].find((x) => x.textContent === label);' \
           ' const e = document.getElementById(l.htmlFor); e.value = value; e.dispatchEvent(new Event("input")); }'
    note = '[...document.querySelectorAll(".note")].map((n) => n.textContent).join(" ")'
    bands = '[...document.querySelectorAll(".band")].map((b) => b.textContent).join(" ")'
    dialog = 'document.querySelector("dialog[open]")'

    page.open("#/chat")
    toggle = 'document.querySelector(".theme-toggle")'
    assert page.evaluate(f'{toggle}.getAttribute("aria-label")') == "Switch to the light theme"
    page.evaluate(f'{toggle}.click()')
    eventually(lambda: alex.get("/api/me").json()["theme"] == "light", "the theme stored as light")
    page.wait_for(f'{toggle}.getAttribute("aria-label") === "Switch to the dark theme"')
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    page.evaluate(f'{toggle}.click()')
    eventually(lambda: alex.get("/api/me").json()["theme"] == "dark", "the theme stored as dark again")
    page.wait_for(f'{toggle}.getAttribute("aria-label") === "Switch to the light theme"')
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    yield "the light and dark button switches the theme, and the account keeps it"

    page.open("#/profile")
    page.evaluate(f'({fill})("Display name", "Alex Example")')
    page.evaluate(f'({click})("Save")')
    eventually(lambda: alex.get("/api/me").json()["display_name"] == "Alex Example", "the display name stored")
    page.wait_for('document.querySelector(".who-name").textContent === "Alex Example"')
    page.evaluate(f'({fill})("Username", "Alexis")')
    assert page.evaluate('[...document.querySelectorAll("input")].find((i) => i.value === "alexis") !== undefined')
    page.evaluate(f'({click})("Save")')
    eventually(lambda: alex.get("/api/me").json()["username"] == "alexis", "the username stored")
    page.wait_for('document.querySelector("[aria-busy=true]") === null')
    page.evaluate(f'({fill})("Username", "alex")')
    page.evaluate(f'({click})("Save")')
    eventually(lambda: alex.get("/api/me").json()["username"] == "alex", "the username stored back")
    page.wait_for('document.querySelector("[aria-busy=true]") === null')
    yield "profile settings change the display name, shown in the list's foot, and the username, lowercased as typed"

    assert page.evaluate('[...document.querySelectorAll(".settings h2")].every((t) => t.textContent !== "Theme")')
    contrast = 'document.querySelector(".contrast-toggle")'
    for press, theme, pressed in ((contrast, "dark-hc", "true"), (toggle, "light-hc", "true"),
                                  (contrast, "light", "false"), (toggle, "dark", "false")):
        page.evaluate(f'{press}.click()')
        eventually(lambda: alex.get("/api/me").json()["theme"] == theme, f"the theme stored as {theme}")
        page.wait_for(f'document.documentElement.dataset.theme === "{theme}"'
                      f' && {contrast}.getAttribute("aria-pressed") === "{pressed}"')
    yield ("profile settings have no theme; the high contrast button turns it on and off, pressed while it is on,"
           " the light and dark button keeps it, and the account keeps each")

    # Every text's size on the page, each written as it is styled.
    texts = ('[...document.body.querySelectorAll("*")].filter((e) => e.checkVisibility() && [...e.childNodes]'
             '.some((n) => n.nodeType === 3 && n.data.trim())).map((e) => parseFloat(getComputedStyle(e).fontSize))')
    chosen = '[...document.querySelectorAll(".text-sizes [aria-pressed=true]")].map((b) => b.textContent)'
    page.evaluate('document.querySelector(".tabs [href=\'#/profile/appearance\']").click()')
    page.wait_for('document.querySelector(".text-sizes") !== null')
    assert page.evaluate(chosen) == ["Medium"], page.evaluate(chosen)
    medium = page.evaluate(texts)
    assert len(medium) > 10 and page.evaluate("parseFloat(getComputedStyle(document.body).fontSize)") == 15, medium
    for label, body in (("Small", 12), ("Large", 18), ("Huge", 22)):
        page.evaluate(f'[...document.querySelectorAll(".text-sizes button")].find((b) => b.textContent === "{label}").click()')
        assert page.evaluate(chosen) == [label], page.evaluate(chosen)
        grown = page.evaluate(texts)
        assert [round(size * 15 / body, 2) for size in grown] == [round(size, 2) for size in medium], (label, medium, grown)
    heights = {}
    for label in ("Small", "Medium", "Large"):
        page.evaluate(f'[...document.querySelectorAll(".text-sizes button")].find((b) => b.textContent === "{label}").click()')
        heights[label] = page.evaluate('document.querySelector(".text-sizes .button").offsetHeight')
    assert heights["Small"] <= 32 and heights["Medium"] >= 40 and heights["Large"] >= 40, heights
    page.evaluate('[...document.querySelectorAll(".text-sizes button")].find((b) => b.textContent === "Huge").click()')
    page.cookie(cookie, None)
    page.open("#/sign-in")
    assert page.evaluate("parseFloat(getComputedStyle(document.body).fontSize)") == 22
    page.cookie(cookie, signed_in("alex", PASSWORD).cookies[cookie])
    page.open("#/profile/appearance")
    assert page.evaluate(chosen) == ["Huge"], page.evaluate(chosen)
    page.evaluate('localStorage.setItem("lmconman.textSize", "enormous")')
    page.open("#/profile/appearance")
    assert page.evaluate(chosen) == ["Medium"], page.evaluate(chosen)
    page.evaluate('[...document.querySelectorAll(".text-sizes button")].find((b) => b.textContent === "Medium").click()')
    yield ("Appearance sets the text size, every text on the page growing or shrinking by the same measure, buttons and the"
           " list's rows closer together at small, and the browser"
           " keeps it when the page is loaded again and when signed out; a size it does not know is medium")

    def stored() -> tuple:
        me = alex.get("/api/me").json()
        return me["theme"], me["custom_theme_on"], me["custom_theme"]

    def open_picker(color: str) -> None:
        page.evaluate(f'{{ const s = document.querySelector("[data-color={color}]"); s.focus(); s.click(); }}')
        assert page.evaluate(f'{picker}.closest("dialog").matches(":modal")')

    def close_picker(word: str) -> None:
        page.evaluate(f'[...document.querySelectorAll("dialog[open] .dialog-foot button")].find((b) => b.textContent === "{word}").click()')
        page.wait_for('document.querySelector("dialog") === null')

    def type_code(value: str) -> None:
        page.evaluate(f'{{ const i = {picker}.querySelector("[type=text]"); i.value = "{value}";'
                      ' i.dispatchEvent(new Event("input")); i.dispatchEvent(new Event("change")); }')

    def pick(color: str, value: str) -> None:
        open_picker(color)
        type_code(value)
        close_picker("Save")

    def slide(part: str, value: int) -> None:
        page.evaluate(f'{{ const i = {picker}.querySelector("[data-part={part}]"); i.value = "{value}"; i.dispatchEvent(new Event("input")); }}')

    picker = 'document.querySelector("dialog[open] .color-picker")'
    places = f'[...{picker}.querySelectorAll("[type=range]")].map((s) => Number(s.value))'
    behind = "getComputedStyle(document.body).backgroundColor"
    shown = '[...document.querySelectorAll(".swatch-row")].filter((r) => r.checkVisibility()).length'
    line = '(name) => document.querySelector(`[data-color=${name}]`).closest(".swatch-row").querySelector(".swatch-warning").textContent'
    resets = '[...document.querySelectorAll(".swatch-row .button-small:not([hidden])")].map((b) => b.getAttribute("aria-label"))'
    switch = 'document.querySelector(".switch-input")'
    fixed = 'document.querySelector(".button-fixed")'
    dark = page.evaluate(behind)
    assert page.evaluate(shown) == 0
    page.evaluate(f'{switch}.click()')
    eventually(lambda: stored() == ("custom", True, {"base": "dark", "colors": {}}), "the custom theme on")
    page.wait_for(f'{contrast}.disabled && {toggle}.getAttribute("aria-label") === "Switch to the light theme"')
    assert page.evaluate(behind) == dark and page.evaluate(shown) == 8 and page.evaluate(f"{fixed}.hidden")
    page.evaluate('document.querySelector(".more-colors summary").click()')
    assert page.evaluate(shown) == 30, page.evaluate(shown)
    open_picker("bg")
    type_code("#f0e0c0")
    assert page.evaluate(behind) == "rgb(240, 224, 192)" and stored()[2]["colors"] == {}, page.evaluate(behind)
    close_picker("Cancel")
    assert page.evaluate(behind) == dark and stored()[2]["colors"] == {} and page.evaluate(resets) == [], page.evaluate(behind)
    pick("bg", "#f0e0c0")
    eventually(lambda: stored()[2]["colors"] == {"bg": "#f0e0c0"}, "the page's color stored")
    assert page.evaluate('[...document.querySelectorAll(".swatch-warning")].every((w) => w.textContent === "")')
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
    pick("text", "#f0e0c0")
    assert page.evaluate(f'({line})("text")').startswith("Hard to read on the page"), page.evaluate(f'({line})("text")')
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(240, 224, 192)"
    assert page.evaluate(resets) == ["Reset Page", "Reset Text"], page.evaluate(resets)
    assert page.evaluate(f'[getComputedStyle({fixed}).color, getComputedStyle({fixed}).backgroundColor]') == ["rgb(0, 0, 0)", "rgb(255, 255, 255)"]
    page.evaluate('document.querySelector("[aria-label=\'Reset Text\']").click()')
    assert page.evaluate(f'({line})("text")') == "" and page.evaluate(resets) == ["Reset Page"]
    eventually(lambda: stored()[2]["colors"] == {"bg": "#f0e0c0"}, "the text's color reset")
    page.evaluate(f'{fixed}.click()')
    eventually(lambda: stored()[2]["colors"] == {}, "every color reset")
    assert page.evaluate(behind) == dark
    page.evaluate(f'{fixed}.click()')
    eventually(lambda: stored()[2]["colors"] == {"bg": "#f0e0c0"}, "the reset undone")
    assert page.evaluate(behind) == "rgb(240, 224, 192)"
    yield ("a custom theme starts as a copy of the one in use, shows a color as it is picked and stores it once saved, keeps"
           " the rest readable, says what is hard to read, and resets one color or all, which can be undone")

    open_picker("bg")
    code = f'{picker}.querySelector("[type=text]").value'
    samples = f'[...{picker}.querySelectorAll(".color-sample span")].map((s) => getComputedStyle(s).backgroundColor)'
    assert page.evaluate(places) != [240, 100, 50] and page.evaluate(code) == "#f0e0c0"
    type_code("00F")
    assert page.evaluate(places) == [240, 100, 50] and page.evaluate(code) == "#0000ff", page.evaluate(places)
    assert page.evaluate(samples) == ["rgb(240, 224, 192)", "rgb(0, 0, 255)"], page.evaluate(samples)
    slide("Lightness", 25)
    assert page.evaluate(behind) == "rgb(0, 0, 128)" and page.evaluate(code) == "#000080", page.evaluate(behind)
    slide("Saturation", 0)
    assert page.evaluate(places) == [240, 0, 25] and page.evaluate(behind) == "rgb(64, 64, 64)", page.evaluate(places)
    slide("Saturation", 100)
    type_code("no color")
    assert page.evaluate(code) == "#000080" and page.evaluate(behind) == "rgb(0, 0, 128)"
    assert page.evaluate('getComputedStyle(document.querySelector("dialog"), "::backdrop").backgroundColor') == "rgba(0, 0, 0, 0)"
    assert stored()[2]["colors"] == {"bg": "#f0e0c0"}, stored()
    tracks = page.evaluate(f'[...{picker}.querySelectorAll("[type=range]")].map((s) => getComputedStyle(s).backgroundImage)')
    assert len(set(tracks)) == 3 and all(track.startswith("linear-gradient") for track in tracks), tracks
    swatch = 'document.querySelector("[data-color=bg]")'
    assert page.evaluate(f"getComputedStyle({swatch}).backgroundColor") == "rgb(0, 0, 128)"
    page.evaluate(f'{picker}.querySelector("[type=text]").dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter" }}))')
    page.wait_for('document.querySelector("dialog") === null')
    eventually(lambda: stored()[2]["colors"] == {"bg": "#000080"}, "the color stored by Enter")
    assert page.evaluate(f"document.activeElement === {swatch}")
    open_picker("bg")
    type_code("#f0e0c0")
    page.evaluate('document.querySelector("dialog").requestClose()')
    page.wait_for('document.querySelector("dialog") === null')
    assert page.evaluate(behind) == "rgb(0, 0, 128)" and page.evaluate(f"getComputedStyle({swatch}).backgroundColor") == "rgb(0, 0, 128)"
    pick("bg", "#f0e0c0")
    eventually(lambda: stored()[2]["colors"] == {"bg": "#f0e0c0"}, "the page's color stored again")
    yield ("a color's square opens a dialog over the page, not dimmed: sliders for hue, saturation and lightness, a gray keeping"
           " its hue, a code of three or six digits, and the color before beside the one now; Save or Enter stores it, closing goes"
           " back, and what is no color changes nothing")

    middle = '(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }'
    edge = page.evaluate('[...document.querySelectorAll(".swatch-row")].filter((r) => r.checkVisibility()).map((r) => r.querySelector(".swatch").getBoundingClientRect().left'
                         ' - r.getBoundingClientRect().left)')
    assert len(set(edge)) == 1 and edge[0] > 40, edge
    assert page.evaluate('document.querySelector("[aria-label=\'Reset Page\']").getBoundingClientRect().right'
                         ' < document.querySelector("[data-color=bg]").getBoundingClientRect().left')
    at = page.evaluate(f'({middle})("[data-color=bg]")')
    page.drag(at, at)
    page.wait_for(f"{picker} !== null")
    grown = page.evaluate('(() => { const d = document.querySelector("dialog"), s = getComputedStyle(d);'
                          ' return [s.animationName, ...s.transformOrigin.split(" ").map(parseFloat).map((v, i) => v + [d.offsetLeft, d.offsetTop][i])]; })()')
    assert grown[0] == "grow" and all(abs(a - b) < 1 for a, b in zip(grown[1:], at)), (grown, at)
    box = page.evaluate('(() => { const r = document.querySelector("dialog").getBoundingClientRect(); return [r.x, r.y, r.right, r.bottom]; })()')
    thumb = page.evaluate(f'({middle})("dialog [data-part=Lightness]")')
    outside = (box[2] + 40, thumb[1])
    page.drag(thumb, outside)
    assert page.evaluate(places)[2] == 100 and page.evaluate(f"{picker} !== null"), page.evaluate(places)
    page.drag(page.evaluate(f'({middle})("dialog [type=text]")'), outside)
    assert page.evaluate(f"{picker} !== null")
    page.drag((box[0] + 4, box[1] + 4), (box[0] + 4, box[1] + 4))
    assert page.evaluate(f"{picker} !== null")
    page.drag(outside, outside)
    page.wait_for('document.querySelector("dialog") === null')
    assert page.evaluate(behind) == "rgb(240, 224, 192)" and stored()[2]["colors"] == {"bg": "#f0e0c0"}, stored()
    yield ("Reset stands left of its color's square, and the squares line up without it; the dialog grows out of the square"
           " pressed, and a press outside it cancels, and a slider or selected text let go outside does not")

    for theme, label in (("light", "Switch to the dark theme"), ("dark", "Switch to your custom theme"),
                         ("custom", "Switch to the light theme")):
        page.evaluate(f'{toggle}.click()')
        eventually(lambda: stored()[0] == theme, f"the theme stored as {theme}")
        page.wait_for(f'{toggle}.getAttribute("aria-label") === "{label}"')
        assert (page.evaluate(behind) == "rgb(240, 224, 192)") == (theme == "custom"), theme
        assert page.evaluate(f"{contrast}.disabled") == (theme == "custom"), theme
        mark = {"light": "icon-sun", "dark": "icon-moon", "custom": "custom-glyph"}[theme]
        assert page.evaluate(f"{toggle}.firstElementChild.classList.contains('{mark}')"), theme
    page.cookie(cookie, None)
    page.open("#/sign-in")
    assert page.evaluate(behind) == "rgb(240, 224, 192)", page.evaluate(behind)
    page.cookie(cookie, signed_in("alex", PASSWORD).cookies[cookie])
    page.open("#/profile/appearance")
    assert page.evaluate(behind) == "rgb(240, 224, 192)" and page.evaluate(shown) == 8
    page.evaluate(f'{switch}.click()')
    eventually(lambda: stored() == ("dark", False, {"base": "dark", "colors": {"bg": "#f0e0c0"}}), "the custom theme off")
    page.wait_for(f'{toggle}.getAttribute("aria-label") === "Switch to the light theme" && !{contrast}.disabled')
    assert page.evaluate(behind) == dark and page.evaluate(shown) == 0
    page.evaluate(f'{switch}.click()')
    page.wait_for(f'{behind} === "rgb(240, 224, 192)"')
    page.evaluate(f'{switch}.click()')
    eventually(lambda: stored()[:2] == ("dark", False), "the custom theme off again")
    page.wait_for(f'{toggle}.getAttribute("aria-label") === "Switch to the light theme"')
    page.open("#/profile")
    yield ("while the custom theme is on, the light and dark button goes light, dark, custom, marked with the one in use, with"
           " high contrast off in the last;"
           " the browser keeps it when signed out; turned off, it is no choice, and its colors come back when it is on again")

    page.evaluate(f'({fill})("New password", "Brand New-Horse 55-Battery!")')
    typed = page.evaluate('{ const l = [...document.querySelectorAll("label")].find((x) => x.textContent === "New password");'
                          ' document.getElementById(l.htmlFor).value }')
    rules = page.evaluate('[...document.querySelectorAll(".checklist-columns .rule")].map((r) => r.textContent)')
    columns = page.evaluate('getComputedStyle(document.querySelector(".checklist-columns")).gridTemplateColumns.split(" ").length')
    assert (typed, len(rules), columns) == ("BrandNew-Horse55-Battery!", 5, 2), (typed, rules, columns)
    assert not any("space" in rule.lower() for rule in rules), rules
    new = "Brand-New-Horse-55-Battery!"
    page.evaluate(f'({fill})("Current password", "not-the-password")')
    page.evaluate(f'({fill})("New password", "{new}")')
    page.evaluate(f'({fill})("The new password again", "{new}")')
    page.evaluate(f'({click})("Change password")')
    page.wait_for(f'{bands}.includes("The current password is not right.")')
    page.evaluate(f'({fill})("Current password", "{PASSWORD}")')
    page.evaluate(f'({click})("Change password")')
    page.wait_for(f'{note}.includes("The password is changed")')
    assert alex.get("/api/me").status_code == 401
    alex = signed_in("alex", new)
    yield ("a password takes no spaces as they are typed, and its checklist, in two columns, has no line for them;"
           " a wrong current password is refused; the right one changes the password and signs out the other sessions")

    page.evaluate(f'({click})("Sign out everywhere else")')
    page.wait_for(f'{note}.includes("Signed out of 1 other session.")')
    assert alex.get("/api/me").status_code == 401
    alex = signed_in("alex", new)
    yield "Sign out everywhere else ends every other session"

    page.evaluate(f'({click})("Give up admin")')
    page.wait_for(f'{dialog} !== null')
    shown = page.evaluate(f'[{dialog}.querySelector(".band").textContent,'
                          f' [...{dialog}.querySelectorAll("footer button")].map((b) => b.textContent)]')
    assert shown == ["You are the only administrator. Make another account an admin first.", ["Close"]], shown
    page.evaluate(f'{dialog}.close()')
    yield "giving up admin as the only admin shows the refusal, and only Close"

    page.open("#/admin")
    page.wait_for('document.querySelector(".connections") !== null')
    tabs = page.evaluate('[...document.querySelectorAll(".tabs .tab")].map((t) => [t.textContent, t.getAttribute("aria-current")])')
    assert tabs == [["Connections", "page"], ["Users", None]], tabs
    yield "Administration opens on Connections, the first of its tabs"

    page.open("#/admin/users")
    page.wait_for('document.querySelector(".accounts") !== null')
    page.evaluate('document.querySelector(".switch-input").click()')
    eventually(lambda: alex.get("/api/auth/options").json()["sign_up_open"] is False, "sign-up closed")
    page.evaluate('document.querySelector(".switch-input").click()')
    eventually(lambda: alex.get("/api/auth/options").json()["sign_up_open"] is True, "sign-up open again")
    head = page.evaluate('(() => { const head = document.querySelector(".section-head");'
                         ' return [head.querySelector("h2").textContent, head.lastElementChild.textContent,'
                         ' [...document.querySelectorAll(".settings-section h2")].map((t) => t.textContent)]; })()')
    assert head == ["Sign-up", "Add user", ["Sign-up", "Accounts"]], head
    for username in ("robin", "kim"):
        page.wait_for('document.querySelector("[aria-busy=true]") === null && document.querySelector("dialog[open]") === null')
        page.evaluate(f'({click})("Add user")')
        page.wait_for(f'{dialog}?.querySelector("h2")?.textContent === "Create an account"')
        page.evaluate(f'({fill})("Username", "{username}")')
        page.evaluate(f'({fill})("First password", "{PASSWORD}")')
        page.evaluate(f'({click})("Create account")')
        page.wait_for(f'{dialog} === null && {note}.includes("Created {username}")')
    listed = {a["username"]: a for a in alex.get("/api/admin/accounts").json()}
    assert listed["robin"]["must_change_password"] and listed["kim"]["role"] == "member", listed
    yield ("the sign-up switch closes and opens sign-up; Add user, beside the card's heading, opens a dialog that creates"
           " an account with a first password to change, and closes")

    def row(username: str) -> str:
        return f'[...document.querySelectorAll(".account")].find((r) => r.querySelector(".quiet").textContent === "{username}")'

    page.evaluate(f'[...{row("robin")}.querySelectorAll("button")].find((b) => b.textContent === "Reset password").click()')
    page.wait_for(f'{dialog} !== null')
    page.evaluate(f'{{ const d = {dialog}; const p = d.querySelector("input[type=password]"); p.value = "short";'
                  ' p.dispatchEvent(new Event("input")); d.querySelector(".button-main").click(); }')
    page.wait_for(f'{dialog}.querySelector(".band") !== null')
    page.evaluate(f'{{ const d = {dialog}; const p = d.querySelector("input[type=password]"); p.value = "{new}";'
                  ' p.dispatchEvent(new Event("input")); d.querySelector(".button-main").click(); }')
    page.wait_for(f'{note}.includes("robin\'s password is reset.")')
    assert signed_in("robin", new).get("/api/me").json()["must_change_password"] is True
    page.evaluate(f'[...{row("robin")}.querySelectorAll("button")].find((b) => b.textContent === "Make admin").click()')
    page.wait_for(f'{dialog} !== null')
    page.evaluate(f'{dialog}.querySelector(".button-main").click()')
    eventually(lambda: {a["username"]: a for a in alex.get("/api/admin/accounts").json()}["robin"]["role"] == "admin",
               "robin an admin")
    yield "a reset refuses a weak password and sets a strong one to be changed; Make admin asks first, and makes one"

    page.wait_for(f'{row("kim")} !== undefined')
    page.evaluate(f'[...{row("kim")}.querySelectorAll("button")].find((b) => b.textContent === "Deactivate").click()')
    eventually(lambda: not {a["username"]: a for a in alex.get("/api/admin/accounts").json()}["kim"]["active"],
               "kim deactivated")
    page.wait_for(f'{row("kim")}.querySelector(".status").textContent === "Deactivated"')
    page.evaluate(f'[...{row("kim")}.querySelectorAll("button")].find((b) => b.textContent === "Reactivate").click()')
    eventually(lambda: {a["username"]: a for a in alex.get("/api/admin/accounts").json()}["kim"]["active"],
               "kim active again")
    page.evaluate(f'{row("kim")}.querySelector("[aria-label=\'Delete kim\']").click()')
    page.wait_for(f'{dialog} !== null')
    assert page.evaluate("document.activeElement.textContent") == "Cancel"
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    eventually(lambda: "kim" not in {a["username"] for a in alex.get("/api/admin/accounts").json()}, "kim deleted")
    yield "an account is deactivated and reactivated, and deleted after its confirmation"

    editor = f'{dialog}?.querySelector("h2")?.textContent'
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".connection-item") !== null')
    laid = page.evaluate('(() => { const items = [...document.querySelectorAll(".connection-item")];'
                         ' const [a, b] = items.map((i) => i.getBoundingClientRect());'
                         ' const bar = document.querySelector(".connections-bar"), r = bar.getBoundingClientRect();'
                         ' const first = bar.firstElementChild.getBoundingClientRect(), last = bar.lastElementChild.getBoundingClientRect();'
                         ' return [a.top === b.top && b.left > a.left, bar.firstElementChild.textContent, bar.lastElementChild.textContent,'
                         ' Math.round(first.left - r.left), Math.round(r.right - last.right),'
                         ' items.every((i) => i.querySelector(".connection-edit") !== null),'
                         ' document.querySelector(".connections-card h2").textContent]; })()')
    assert laid == [True, "Refresh all", "Add connection", 0, 0, True, "Connections"], laid
    page.evaluate(f'({click})("Add connection")')
    page.wait_for(f'{editor} === "A new connection"')
    page.evaluate(f'({fill})("Name", "spare")')
    page.evaluate(f'({fill})("Base URL", "http://down.example.lan/v1")')
    page.evaluate(f'({click})("Check")')
    page.wait_for('document.querySelector(".check-result").textContent.includes("Unreachable")')
    page.evaluate(f'({fill})("Base URL", "http://openai.example.lan/v1")')
    page.evaluate(f'({click})("Check")')
    page.wait_for('document.querySelector(".check-result").textContent.includes("OpenAI-compatible, 2 models: whisper-1, qwen3-4b")')
    assert "spare" not in {c["name"] for c in alex.get("/api/admin/connections").json()}
    page.evaluate(f'({click})("Save")')
    page.wait_for(f'{dialog} === null && document.querySelector(".connection-models h2")?.textContent === "Models of spare"'
                  ' && document.querySelector(".model-table") !== null')
    spare = next(c for c in alex.get("/api/admin/connections").json() if c["name"] == "spare")
    assert (spare["detected_protocol"], spare["models_found"]) == ("openai", 2), spare
    menus = page.evaluate('(async () => { const { reported } = await import("/js/describe.js");'
                          ' const labels = [true, false, null].flatMap((v) => [true, false, null].map((t) => reported(v, t)));'
                          ' const menus = [...document.querySelectorAll(".model-table tbody select")];'
                          ' const probe = menus[0].cloneNode(false); probe.style.width = "auto";'
                          ' for (const label of new Set(labels)) probe.add(new Option(label));'
                          ' menus[0].after(probe); const widest = probe.getBoundingClientRect().width; probe.remove();'
                          ' const widths = [...new Set(menus.map((m) => m.getBoundingClientRect().width))];'
                          ' return [menus.length, widths.length, widths[0] >= widest]; })()')
    assert menus == [6, 1, True], menus
    yield ("the connections are cards side by side, each with an edit button, under Refresh all at the left and Add"
           " connection at the right; Add connection opens the editor in a dialog, where Check tries a connection without"
           " saving it, Unreachable and then found, and Save adds it, checks it and closes the dialog, its models shown,"
           " each model's menus one width, wide enough for the longest choice")

    qwen_row = '[...document.querySelectorAll(".model-table tbody tr")].find((r) => r.querySelector("th").textContent === "qwen3-4b")'
    page.evaluate(f'{{ const r = {qwen_row}; const s = r.querySelector("select"); s.value = "no"; s.dispatchEvent(new Event("change"));'
                  ' const w = r.querySelector("input[type=number]"); w.value = "4096"; w.dispatchEvent(new Event("change")); }')
    eventually(lambda: (lambda m: (m["set_chat"], m["set_context"]) == (False, 4096))(next(
        m for m in alex.get(f"/api/connections/{spare['connection_id']}/models").json() if m["name"] == "qwen3-4b")),
        "qwen3-4b set not to chat, with a window of 4096")
    page.evaluate('document.querySelector(".shell").dataset.before = "admin"; location.hash = "#/chat"')
    page.wait_for('document.querySelector(".shell") !== null && document.querySelector(".shell").dataset.before === undefined'
                  ' && document.querySelector(".picker-button") !== null')
    page.evaluate('document.querySelector(".picker-button").click()')
    listed = page.evaluate('[...document.querySelectorAll(".picker-group[aria-label=spare] .picker-option-name")]'
                           '.map((n) => n.textContent)')
    assert listed == ["whisper-1"], listed
    yield "two changes to a model made at once are both kept, and a model set not to chat leaves the picker once administration is left"

    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".connection") !== null')
    def checks() -> dict:
        return {c["connection_id"]: datetime.fromisoformat(c["checked_at"]) for c in alex.get("/api/admin/connections").json()}

    checked = checks()
    page.evaluate(f'({click})("Refresh all")')
    eventually(lambda: all(at > checked[id_] for id_, at in checks().items()), "every connection checked again")
    page.evaluate('document.querySelector("[aria-label=\'Edit: spare\']").click()')
    page.wait_for(f'{editor} === "spare"')
    foot = page.evaluate(f'(() => {{ const f = {dialog}.querySelector(".dialog-foot"), r = f.getBoundingClientRect();'
                         ' const buttons = [...f.querySelectorAll("button")];'
                         ' return [buttons.map((b) => b.textContent),'
                         ' buttons[1].getBoundingClientRect().left > r.left + r.width / 2]; })()')
    assert foot == [["Cancel", "Remove", "Save"], True], foot
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    page.wait_for('document.querySelectorAll("dialog[open]").length === 2')
    page.evaluate('[...document.querySelectorAll("dialog[open]")].pop().querySelector(".button-danger").click()')
    eventually(lambda: "spare" not in {c["name"] for c in alex.get("/api/admin/connections").json()}, "spare removed")
    page.wait_for(f'{dialog} === null && document.querySelector("[aria-label=\'Edit: spare\']") === null')
    yield ("Refresh all checks every connection; a connection's edit button opens its editor, with Cancel at the left and"
           " Remove and Save at the right, and Remove takes it away after its confirmation")

    def vault() -> dict:
        return next(c for c in alex.get("/api/admin/connections").json() if c["name"] == "vault")

    page.evaluate(f'({click})("Add connection")')
    page.wait_for(f'{editor} === "A new connection"')
    page.evaluate(f'({fill})("Name", "vault")')
    page.evaluate(f'({fill})("Base URL", "http://locked.example.lan/v1")')
    page.evaluate(f'({click})("Check")')
    page.wait_for('document.querySelector(".check-result").textContent.includes("Refused the key")')
    page.evaluate(f'({fill})("Key", "{KEY}")')
    page.evaluate(f'({click})("Check")')
    page.wait_for('document.querySelector(".check-result").textContent.includes("2 models")')
    page.evaluate(f'({click})("Save")')
    page.wait_for(f'{dialog} === null && document.querySelector(".connection-models h2")?.textContent === "Models of vault"')
    assert (vault()["has_key"], vault()["models_found"], vault()["check_error"]) == (True, 2, None), vault()
    page.evaluate('document.querySelector("[aria-label=\'Edit: vault\']").click()')
    page.wait_for(f'{editor} === "vault"')
    page.evaluate(f'[...{dialog}.querySelectorAll(".choice")]'
                  '.find((c) => c.textContent === "Remove the saved key").querySelector("input").click()')
    page.evaluate(f'({click})("Save")')
    eventually(lambda: (lambda c: (c["has_key"], c["check_error"]) == (False, "unauthorized"))(vault()),
               "the key removed, and the server refusing the connection without it")
    page.wait_for(f'{dialog} === null')
    yield "a key the server refuses is said; with the key, the connection is found and saved with it; the key is removed"

    def pi_model() -> dict:
        pi = next(c for c in alex.get("/api/admin/connections").json() if c["name"] == "pi")
        return alex.get(f"/api/connections/{pi['connection_id']}/models").json()[0]

    def found_out(label: str) -> list:
        page.evaluate(f'[...document.querySelectorAll(".model-find button")]'
                      f'.find((b) => (b.getAttribute("aria-label") || b.textContent) === "{label}").click()')
        page.wait_for(f'{dialog} !== null')
        page.evaluate(f'{dialog}.querySelector(".button-main").click()')
        page.wait_for('document.querySelector(".findings") !== null && document.querySelector(".findings").dataset.before === undefined')
        return page.evaluate('[...document.querySelectorAll(".findings li")]'
                             '.map((l) => [l.className, ...[...l.querySelectorAll("span:not(.icon)")].map((s) => s.textContent)])')

    page.wait_for('document.querySelector("[aria-busy=true]") === null')
    page.evaluate('[...document.querySelectorAll(".connection")].find((c) => c.textContent.startsWith("pi")).click()')
    page.wait_for('document.querySelector(".connection-models h2")?.textContent === "Models of pi"'
                  ' && document.querySelector(".model-table") !== null')
    sent = len(servers.requests)
    page.evaluate(f'({click})("Find out")')
    page.wait_for(f'{dialog} !== null')
    assert page.evaluate("document.activeElement.textContent") == "Cancel"
    page.evaluate(f'{dialog}.querySelector(".dialog-foot .button:not(.button-main)").click()')
    page.wait_for(f'{dialog} === null')
    assert (len(servers.requests), pi_model()["tested_chat"]) == (sent, None), servers.requests[sent:]
    found = found_out(f"Find out: {QWEN}")
    no_audio = "The model's server answered with an error (HTTP 404). It said: File Not Found"
    assert found == [["found", f"{QWEN}: chats"], ["not-found", f"{QWEN}: did not transcribe audio", no_audio]], found
    assert (pi_model()["tested_chat"], pi_model()["tested_speech"]) == (True, False), pi_model()
    choices = page.evaluate('[...document.querySelectorAll(".model-table tbody select")]'
                            '.map((s) => s.selectedOptions[0].textContent)')
    assert choices == ["Yes, tested", "Yes, reported", "No, tested"], choices
    page.evaluate('document.querySelector(".findings").dataset.before = "found"')
    again = found_out(f"Find out: {QWEN}")
    assert again == found, again
    page.evaluate('document.querySelector(".findings").dataset.before = "again"')
    assert found_out("Find out all") == [], found_out
    assert page.evaluate('document.querySelector(".findings").textContent') == "Nothing was left to find out."
    yield ("Find out asks first, and Cancel sends nothing; it says what it found and why a test failed, the choices"
           " read Yes, tested and No, tested; the model's own Find out tests it again, and Find out all leaves"
           " what was tested")

    page.evaluate('[...document.querySelectorAll(".connection")].find((c) => c.textContent.startsWith("gateway")).click()')
    page.wait_for('document.querySelector(".connection-models h2")?.textContent === "Models of gateway"'
                  ' && document.querySelector(".model-table") !== null')
    rows = page.evaluate('[...document.querySelectorAll(".model-table tbody tr")]'
                         '.map((r) => [r.querySelector("th").textContent, r.querySelector(".model-find button")?.getAttribute("aria-label")])')
    assert rows == [["qwen3-4b", "Find out: qwen3-4b"], ["whisper-1", "Find out: whisper-1"]], rows
    found_out("Find out: whisper-1")
    assert page.evaluate('document.querySelector(".findings").textContent') == "Nothing was left to find out."
    page.evaluate('document.querySelector(".findings").dataset.before = "whisper-1"')
    found = found_out("Find out all")
    no_chat = "The model's server answered with an error (HTTP 404). It said: not found"
    unheard = "The transcript had less than half of the words that were spoken. It said: Explain this."
    assert found == [["not-found", "qwen3-4b: did not chat", no_chat],
                     ["not-found", "qwen3-4b: did not transcribe audio (6% accurate)", unheard]], found
    speech = page.evaluate('[...document.querySelectorAll(".model-table tbody tr")]'
                           '.find((r) => r.querySelector("th").textContent === "qwen3-4b")'
                           '.querySelectorAll("select")[2].selectedOptions[0].textContent')
    assert speech == "No, tested", speech
    yield ("each model has its own Find out, which tests that model alone, and Find out all, at the head of the column,"
           " tests every model of the connection; a transcript's line gives its accuracy")

    def gateway_models() -> dict:
        gateway = next(c for c in alex.get("/api/admin/connections").json() if c["name"] == "gateway")
        return {m["name"]: m for m in alex.get(f"/api/connections/{gateway['connection_id']}/models").json()}

    def listed() -> list:
        return [m["name"] for m in alex.get("/api/models").json() if m["connection_name"] == "gateway"]

    switch = 'document.querySelector("[aria-label=\'On: qwen3-4b\']")'
    first = page.evaluate('[document.querySelector(".model-table thead th").textContent,'
                          ' [...document.querySelectorAll(".model-table tbody tr")].every((r) =>'
                          ' r.firstElementChild.querySelector("input[type=checkbox]")?.getAttribute("aria-label")'
                          ' === `On: ${r.querySelector("th").textContent}`)]')
    assert first == ["On", True], first
    page.evaluate(f'{switch}.click()')
    eventually(lambda: gateway_models()["qwen3-4b"]["enabled"] is False, "qwen3-4b off")
    assert page.evaluate(f'{switch}.closest("tr").classList.contains("model-off")')
    assert "qwen3-4b" not in listed(), listed()
    page.evaluate(f'{switch}.click()')
    eventually(lambda: gateway_models()["qwen3-4b"]["enabled"] is True, "qwen3-4b on again")
    assert "qwen3-4b" in listed(), listed()
    removed = gateway_models()["whisper-1"]["model_id"]
    page.evaluate('document.querySelector("[aria-label=\'Remove: whisper-1\']").click()')
    page.wait_for(f'{dialog} !== null')
    assert page.evaluate("document.activeElement.textContent") == "Cancel"
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    page.wait_for('document.querySelector("[aria-label=\'Remove: whisper-1\']") === null')
    assert "whisper-1" not in gateway_models() and "whisper-1" not in listed()
    page.evaluate(f'({click})("Refresh all")')
    page.wait_for('document.querySelector("[aria-label=\'Remove: whisper-1\']") !== null')
    back = gateway_models()["whisper-1"]
    assert back["model_id"] != removed and back["enabled"] and back["set_speech"] is None, back
    yield ("each model's On is the first of its row; a model turned off leaves the lists and comes back on; a removed"
           " model leaves them, after asking, and Refresh all brings it back as new")

    opener = '[...document.querySelectorAll(".model-open")].find((b) => b.querySelector(".model-open-name").textContent === "qwen3-4b")'
    gateway = '[...document.querySelectorAll(".connection")].find((c) => c.textContent.startsWith("gateway")).click()'
    page.size(390, 844, True)
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".connection") !== null')
    page.evaluate(gateway)
    page.wait_for('document.querySelector(".connection-models h2")?.textContent === "Models of gateway"')
    listed_here = page.evaluate('[document.querySelector(".models .table-scroll").checkVisibility(),'
                                ' document.querySelector(".model-list").checkVisibility(),'
                                ' [...document.querySelectorAll(".model-open-name")].map((n) => n.textContent),'
                                ' [...document.querySelectorAll(".model-list-bar button")].map((b) => b.textContent)]')
    assert listed_here == [False, True, ["qwen3-4b", "whisper-1"], ["Find out all"]], listed_here
    page.evaluate(f'{opener}.click()')
    page.wait_for(f'{editor} === "qwen3-4b"')
    inside = page.evaluate(f'[[...{dialog}.querySelectorAll("label")].map((l) => l.textContent),'
                           f' {dialog}.querySelector("input[type=checkbox]").checked,'
                           f' [...{dialog}.querySelectorAll(".dialog-foot button")].map((b) => b.textContent)]')
    assert inside == [["On", "Chats", "Reads images", "Transcribes", "Window"], True, ["Close", "Find out", "Remove"]], inside
    page.evaluate(f'{{ const s = {dialog}.querySelectorAll("select")[1]; s.value = "yes"; s.dispatchEvent(new Event("change")); }}')
    eventually(lambda: gateway_models()["qwen3-4b"]["set_images"] is True, "qwen3-4b set to read images, from its dialog")
    page.evaluate(f'{dialog}.querySelector("input[type=checkbox]").click()')
    eventually(lambda: gateway_models()["qwen3-4b"]["enabled"] is False, "qwen3-4b off, from its dialog")
    page.evaluate(f'[...{dialog}.querySelectorAll(".dialog-foot button")].find((b) => b.textContent === "Close").click()')
    page.wait_for(f'{dialog} === null && {opener}?.querySelector(".chip")?.textContent === "Off"')
    page.evaluate(f'{opener}.click()')
    page.wait_for(f'{editor} === "qwen3-4b"')
    sent = len(servers.requests)
    page.evaluate(f'[...{dialog}.querySelectorAll(".dialog-foot button")].find((b) => b.textContent === "Find out").click()')
    page.wait_for(f'{editor} === "Find out what qwen3-4b can do?" && document.querySelectorAll("dialog[open]").length === 1')
    page.evaluate(f'{dialog}.querySelector(".dialog-foot .button:not(.button-main)").click()')
    page.wait_for(f'{dialog} === null')
    assert len(servers.requests) == sent, servers.requests[sent:]
    page.size(1280, 800, False)
    qwen_cells = '[...document.querySelectorAll(".model-table tbody tr")].find((r) => r.querySelector("th").textContent === "qwen3-4b")'
    wide = page.evaluate(f'[document.querySelector(".models .table-scroll").checkVisibility(),'
                         f' document.querySelector(".model-list").checkVisibility(),'
                         f' {qwen_cells}.querySelectorAll("select")[1].value, {qwen_cells}.querySelector("input[type=checkbox]").checked]')
    assert wide == [True, False, "yes", False], wide
    page.evaluate(f'{{ const r = {qwen_cells}; r.querySelector("input[type=checkbox]").click();'
                  ' const s = r.querySelectorAll("select")[1]; s.value = "server"; s.dispatchEvent(new Event("change")); }')
    eventually(lambda: (lambda m: (m["enabled"], m["set_images"]) == (True, None))(gateway_models()["qwen3-4b"]),
               "qwen3-4b on again, as its server reports it")
    yield ("on a phone each model is a row that opens its dialog: On, its three menus and its window, saved as they"
           " change, and Find out, which asks first, and Remove; a model turned off is marked Off, and Find out all"
           " heads the list; at a desktop's width the table, its row showing what the dialog changed")

    vision = alex.post("/api/admin/connections", json={"name": "vision", "base_url": "http://vision.example.lan/v1"})
    alex.post(f"/api/connections/{vision.json()['connection_id']}/check").raise_for_status()
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".connection") !== null')
    page.evaluate('[...document.querySelectorAll(".connection")].find((c) => c.textContent.startsWith("vision")).click()')
    page.wait_for('document.querySelector(".connection-models h2")?.textContent === "Models of vision"')
    page.evaluate('[...document.querySelectorAll(".model-find button")].find((b) => b.textContent === "Find out all").click()')
    page.wait_for(f'{dialog} !== null')
    guess = f'{dialog}.querySelector("input[type=number]")'
    assert page.evaluate(f'{guess}.value') == "4096"
    sent = len(servers.requests)
    page.evaluate(f'{guess}.value = "0"; {dialog}.querySelector(".button-main").click()')
    page.wait_for(f'{dialog}.querySelector(".problem").textContent !== ""')
    assert page.evaluate(f'[{dialog} !== null, {dialog}.querySelector(".problem").textContent]') == [
        True, "The guess for the window is a whole number of tokens above 0."]
    page.evaluate(f'{dialog}.querySelector(".dialog-foot .button:not(.button-main)").click()')
    page.wait_for(f'{dialog} === null')
    assert len(servers.requests) == sent, servers.requests[sent:]
    found = found_out("Find out all")
    assert ["found", "sees: reads images"] in found, found
    assert ["not-found", "blind: did not read images",
            "The model did not name the color of the picture it was sent. It said: Hi"] in found, found
    assert ["found", "sees: window 2867 tokens, tested (6 tries)"] in found, found
    sees = '[...document.querySelectorAll(".model-table tbody tr")].find((r) => r.querySelector("th").textContent === "sees")'
    images = page.evaluate(f'{sees}.querySelectorAll("select")[1].selectedOptions[0].textContent')
    assert images == "Yes, tested", images
    window = page.evaluate(f'{sees}.querySelector("input[type=number]").placeholder')
    assert window == "2867, tested", window
    yield ("Find out asks a model the color of two plain pictures: one that names them reads images, Yes, tested;"
           " one that does not is said to, with what it said")
    yield ("Find out's guess for a window starts at 4096, and one of 0 is refused in the dialog, with nothing sent;"
           " a window found reads as tested")

    jamie = signed_in("jamie", PASSWORD)
    own = 'document.querySelector(".own-servers")'
    page.cookie(cookie, jamie.cookies[cookie])
    page.open("#/profile")
    page.evaluate('[...document.querySelectorAll(".tab")].find((t) => t.textContent === "Connections").click()')
    page.wait_for(f'location.hash === "#/profile/connections"'
                  f' && {own}?.querySelector(".connections")?.textContent === "No connections yet."')
    assert page.evaluate('document.querySelector(".tab[aria-current=page]").textContent') == "Connections"
    assert page.evaluate(f'[{own}.querySelector("h2").textContent, {own}.querySelector(".connections").textContent]') == [
        "Personal Connections", "No connections yet."]
    page.evaluate(f'({click})("Add connection")')
    page.wait_for(f'{dialog}?.querySelector("h2")?.textContent === "A new connection"')
    page.evaluate(f'({fill})("Name", "pi"); ({fill})("Base URL", "http://llama.example.lan:8080/v1");'
                  f' {dialog}.querySelector(".button-main").click()')
    page.wait_for(f'{dialog} === null && {own}.querySelector(".connection-models h2")?.textContent === "Models of pi"')
    assert [c["name"] for c in jamie.get("/api/own/connections").json()] == ["pi"]
    assert len([c for c in alex.get("/api/admin/connections").json() if c["name"] == "pi"]) == 1
    page.open("#/chat")
    page.wait_for('document.querySelector(".picker-button") !== null')
    foot = page.evaluate('[...document.querySelector(".sidebar-foot").childNodes].map((n) => n.textContent)')
    assert foot == ["jamie"], foot
    page.evaluate('document.querySelector(".picker-button").click()')
    groups =page.evaluate('[...document.querySelectorAll(".picker-group")].map((g) => [g.getAttribute("aria-label"),'
                           ' [...g.querySelectorAll(".picker-option-name")].map((o) => o.textContent)])')
    assert groups[-1] == ["pi [Personal]", [QWEN]], groups
    assert ["pi", [QWEN]] in groups[:-1] and all(not label.endswith(" [Personal]") for label, _ in groups[:-1]), groups
    yield ("a member adds a model server of their own in profile settings, named as a household one; its models"
           " follow the household's in the picker, apart and marked as theirs, and in no one else's list")

    page.cookie(cookie, alex.cookies[cookie])
    page.open("#/admin/connections")
    members ='[...document.querySelectorAll(".member-servers tbody tr")].map((r) => [...r.children].map((c) => c.textContent))'
    page.wait_for('document.querySelector(".member-servers") !== null')
    assert page.evaluate(members) == [["jamie", "pi", "http://llama.example.lan:8080/v1", QWEN, "Remove"]], \
        page.evaluate(members)
    page.size(390, 844, True)
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".member-servers") !== null')
    narrow = page.evaluate('(() => { const pane = document.querySelector(".settings"), edge = pane.getBoundingClientRect().right;'
                           ' const [a, b] = [...document.querySelectorAll(".connection-item")].map((i) => i.getBoundingClientRect());'
                           ' const add = [...document.querySelectorAll(".connections-bar button")].pop().getBoundingClientRect();'
                           ' return [pane.scrollWidth <= pane.clientWidth, b.top > a.top && b.left === a.left, add.right <= edge]; })()')
    page.size(1280, 800, False)
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".member-servers") !== null')
    assert narrow == [True, True, True], narrow
    switch = '[...document.querySelectorAll(".switch-input")].find((s) => s.closest("section").querySelector("h2").textContent === "Members\' own servers")'
    page.evaluate(f'{switch}.click()')
    eventually(lambda: next(s for s in alex.get("/api/admin/settings").json()
                            if s["key"] == "allow_own_servers")["value"] is False, "adding closed")
    page.cookie(cookie, jamie.cookies[cookie])
    page.open("#/profile/connections")
    page.wait_for(f'{own}?.querySelector(".connection-models") !== null')
    shown = page.evaluate(f'[{own}.querySelector(".hint").textContent,'
                          f' [...{own}.querySelectorAll("button")].some((b) => b.textContent === "Add connection")]')
    assert shown == ["Your administrator has turned off adding servers of your own. The ones you have still work.",
                     False], shown
    page.cookie(cookie, alex.cookies[cookie])
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".member-servers") !== null')
    page.evaluate(f'{switch}.click()')
    eventually(lambda: next(s for s in alex.get("/api/admin/settings").json()
                            if s["key"] == "allow_own_servers")["value"] is True, "adding open again")
    page.evaluate('document.querySelector("[aria-label=\'Remove: pi of jamie\']").click()')
    page.wait_for(f'{dialog} !== null')
    assert page.evaluate("document.activeElement.textContent") == "Cancel"
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    page.wait_for('document.querySelector(".member-servers") === null')
    assert jamie.get("/api/own/connections").json() == []
    yield ("the admin sees members' servers, and on a phone, with their table, the connections one to a row and nothing"
           " past the screen; closes adding them, which a member's profile then says, opens it again, and removes one"
           " after asking")

    page.open("#/profile")
    page.evaluate(f'({click})("Give up admin")')
    page.wait_for(f'{dialog} !== null')
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    eventually(lambda: alex.get("/api/me").json()["role"] == "member", "alex a member")
    page.wait_for('![...document.querySelectorAll(".side-link")].some((l) => l.textContent === "Administration")')
    page.open("#/admin/users")
    page.wait_for('location.hash === "#/profile"')
    yield "with another admin, giving up admin is confirmed and done; administration then opens profile settings"

    signed_out = 'location.hash === "#/sign-in" && document.querySelector(".card-page form") !== null'
    jamie = signed_in("jamie", PASSWORD)
    page.cookie(cookie, jamie.cookies[cookie])
    page.open("#/profile")
    page.wait_for('document.querySelector(".settings-section") !== null')
    other = signed_in("jamie", PASSWORD)
    other.post("/api/me/sign-out-others").raise_for_status()
    page.evaluate('window.dispatchEvent(new Event("focus"))')
    page.wait_for(signed_out)
    page.cookie(cookie, other.cookies[cookie])
    page.open("#/profile")
    page.wait_for('document.querySelector(".settings-section") !== null')
    signed_in("jamie", PASSWORD).post("/api/me/sign-out-others").raise_for_status()
    page.evaluate('document.querySelector(".contrast-toggle").click()')
    page.wait_for(signed_out)
    yield ("a session ended under an open page sends it to signing in, when the page is seen again, and when it next"
           " asks the backend anything")

    jamie = signed_in("jamie", PASSWORD)
    page.cookie(cookie, jamie.cookies[cookie])
    page.open("#/profile")
    page.evaluate(f'({click})("Delete my account")')
    page.wait_for(f'{dialog} !== null')
    typed = f'(value) => {{ const i = {dialog}.querySelector("input"); i.value = value; i.dispatchEvent(new Event("input")); }}'
    hint = page.evaluate(f'(() => {{ const i = {dialog}.querySelector("input");'
                         ' return document.getElementById(i.getAttribute("aria-describedby")).textContent; })()')
    assert hint == "Type jamie to enable.", hint
    page.evaluate(f'({typed})("alex")')
    assert page.evaluate(f'{dialog}.querySelector(".button-danger").disabled') is True
    page.evaluate(f'({typed})("jamie")')
    assert page.evaluate(f'{dialog}.querySelector(".button-danger").disabled') is False
    page.evaluate(f'{dialog}.querySelector(".button-danger").click()')
    page.wait_for('document.querySelector(".card-page form") !== null')
    gone = httpx.post(f"{BASE}/api/auth/sign-in", json={"username": "jamie", "password": PASSWORD}, headers={"Origin": BASE})
    assert gone.status_code == 401, gone.text
    yield "deleting one's own account says to type its username and waits for it, then deletes it and signs out"


def settings_screens(page: Page, name) -> None:
    """Profile settings' and administration's screens, each a PNG at
    NAME(screen): profile settings' Account tab, at its top, at Your chats
    and at its end;
    deleting one's account, before and after its username is typed; giving up
    admin as the only admin; their Appearance tab, at medium and at huge, with the custom theme on, and at its end with a color changed; their Connections tab; their Files tab, and deleting all; the users, at their top, adding one, and at the
    accounts; resetting a password; the connections, with the first chosen,
    and its models, and on a phone a model's dialog; its editor, and removing it; members' own servers; and Find out
    on pi, asked and done, after which what it found is forgotten again, so
    that every theme's screens show the same. A shot after a scroll waits two
    frames, until the scroll is drawn."""
    to_end = 'document.querySelector(".settings").scrollTop = document.querySelector(".settings").scrollHeight'
    drawn = 'new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))'
    dialog = 'document.querySelector("dialog[open]") !== null'
    close = 'document.querySelector("dialog[open]").close()'
    button = '(text) => [...document.querySelectorAll(".settings button")].find((b) => b.textContent === text).click()'
    page.open("#/profile")
    page.shot(name("profile"))
    page.evaluate('[...document.querySelectorAll(".settings-section h2")].find((t) => t.textContent === "Your chats")'
                  '.parentElement.scrollIntoView({ block: "center" })')
    page.evaluate(drawn)
    page.shot(name("profile-chats"))
    page.evaluate(to_end)
    page.evaluate(drawn)
    page.shot(name("profile-end"))
    page.evaluate(f'({button})("Delete my account")')
    page.wait_for(dialog)
    page.shot(name("profile-delete"))
    page.evaluate('{ const i = document.querySelector("dialog[open] input"); i.value = "alex"; i.dispatchEvent(new Event("input")); }')
    page.evaluate(drawn)
    page.shot(name("profile-delete-ready"))
    page.evaluate(close)
    page.evaluate(f'({button})("Give up admin")')
    page.wait_for(dialog)
    page.shot(name("profile-give-up"))
    page.evaluate(close)
    page.open("#/profile/appearance")
    page.shot(name("profile-appearance"))
    page.evaluate(f'({button})("Huge")')
    page.evaluate(drawn)
    page.shot(name("profile-appearance-huge"))
    page.evaluate(f'({button})("Medium")')
    page.evaluate('document.querySelector(".switch-input").click()')
    page.wait_for('document.querySelector(".contrast-toggle").disabled')
    page.shot(name("profile-custom"))
    page.evaluate('document.querySelector("[data-color=muted]").click()')
    page.evaluate('{ const i = document.querySelector(".color-picker [type=text]"); i.value = "#777777"; i.dispatchEvent(new Event("input")); }')
    page.evaluate(drawn)
    page.shot(name("profile-custom-picker"))
    page.evaluate('document.querySelector("dialog .button-main").click()')
    page.wait_for('document.querySelector("dialog") === null')
    page.evaluate('document.querySelector(".more-colors summary").click()')
    page.evaluate(to_end)
    page.evaluate(drawn)
    page.shot(name("profile-custom-more"))
    page.evaluate(f'({button})("Reset all colors")')
    page.evaluate('document.querySelector(".switch-input").click()')
    page.wait_for('!document.querySelector(".contrast-toggle").disabled')
    page.open("#/profile/connections")
    page.wait_for('document.querySelector(".own-servers .connection-models h2") !== null')
    page.shot(name("profile-connections"))
    page.open("#/profile/files")
    page.wait_for('document.querySelector(".file-preview img")?.naturalWidth > 0')
    page.shot(name("profile-files"))
    page.evaluate('document.querySelector(".files-bar input").click()')
    page.evaluate('document.querySelector(".files-bar button").click()')
    page.wait_for(dialog)
    page.shot(name("profile-files-delete"))
    page.evaluate(close)
    page.open("#/admin/users")
    page.wait_for('document.querySelector(".accounts") !== null')
    page.shot(name("admin-users"))
    page.evaluate(f'({button})("Add user")')
    page.wait_for(dialog)
    page.shot(name("admin-add-user"))
    page.evaluate(close)
    page.evaluate(to_end)
    page.evaluate(drawn)
    page.shot(name("admin-accounts"))
    page.evaluate(f'({button})("Reset password")')
    page.wait_for(dialog)
    page.shot(name("admin-reset"))
    page.evaluate(close)
    page.open("#/admin/connections")
    page.wait_for('document.querySelector(".model-table") !== null')
    page.shot(name("admin-connections"))
    page.evaluate('document.querySelector(".models").scrollIntoView()')
    page.evaluate(drawn)
    page.shot(name("admin-models"))
    if page.evaluate('matchMedia("(max-width: 720px)").matches'):
        page.evaluate('document.querySelector(".model-open").click()')
        page.wait_for(dialog)
        page.shot(name("admin-model"))
        page.evaluate(close)
        page.wait_for('document.querySelector("dialog[open]") === null')
    page.evaluate('document.querySelector(".connection.chosen + .connection-edit").click()')
    page.wait_for(dialog)
    page.shot(name("admin-edit"))
    page.evaluate('document.querySelector("dialog[open] .button-danger").click()')
    page.wait_for('document.querySelectorAll("dialog[open]").length === 2')
    page.shot(name("admin-remove"))
    page.evaluate('[...document.querySelectorAll("dialog[open]")].reverse().forEach((d) => d.close())')
    page.evaluate('document.querySelector(".member-servers").scrollIntoView({ block: "center" })')
    page.evaluate(drawn)
    page.shot(name("admin-members"))
    page.evaluate('[...document.querySelectorAll(".connection")].find((c) => c.textContent.startsWith("pi")).click()')
    page.wait_for('document.querySelector(".connection-models h2")?.textContent === "Models of pi"'
                  ' && document.querySelector(".model-table") !== null')
    page.evaluate('[...document.querySelectorAll(".connection-models button")].find((b) => b.textContent === "Find out").click()')
    page.wait_for(dialog)
    page.shot(name("admin-find-out"))
    page.evaluate('document.querySelector("dialog[open] .button-main").click()')
    page.wait_for('document.querySelector(".findings") !== null')
    page.evaluate('document.querySelector(".findings").scrollIntoView({ block: "end" })')
    page.evaluate(drawn)
    page.shot(name("admin-found"))
    scratch.owner_query("UPDATE models SET tested_chat = NULL, tested_speech = NULL, tested_at = NULL RETURNING model_id")


def through_nextcloud(page: Page, link_text: str, expression: str) -> None:
    """Clicks the link LINK_TEXT, which goes to the made-up Nextcloud, and
    waits until the page loaded on the way back says EXPRESSION; the page
    before it is marked, so that it is not taken for the one after."""
    page.evaluate('window.lmShotsBefore = true')
    page.evaluate(f'[...document.querySelectorAll("a")].find((a) => a.textContent.trim() === {json.dumps(link_text)}).click()')
    deadline = time.monotonic() + 10
    while True:
        try:
            if page.evaluate('window.lmShotsBefore === undefined && document.body !== null'
                             f' && document.body.dataset.ready === "true" && ({expression})'):
                return
        except RuntimeError:
            pass
        if time.monotonic() > deadline:
            raise TimeoutError(expression)
        time.sleep(0.05)


def nextcloud_flows(page: Page, cookie: str, servers: ShotServers) -> Iterator[str]:
    """Goes through Nextcloud sign-in by the page's own controls, against the
    made-up Nextcloud: connecting alex's account, signing in with it, signing
    up as a new Nextcloud user, and what is refused; checking each step
    against what the backend stored, and gives each step as it passes. Leaves
    sign-up open and alex disconnected. A step that fails raises."""
    alex = signed_in("alex", PASSWORD)
    band = 'document.querySelector(".band") ? document.querySelector(".band").textContent : ""'
    sign_in_with = "Sign in with Nextcloud"

    page.cookie(cookie, signed_in("alex", PASSWORD).cookies[cookie])
    servers.nextcloud_user = "nc-alex"
    page.open("#/profile")
    through_nextcloud(page, "Connect to Nextcloud", 'document.querySelector(".connected") !== null')
    assert page.evaluate('[location.hash, document.querySelector(".connected").textContent]') == [
        "#/profile", "Connected as nc-alex"]
    assert alex.get("/api/me").json()["identities"] == {"nextcloud": "nc-alex"}
    yield "Connect to Nextcloud goes to Nextcloud and back, and profile settings show the Nextcloud user"

    page.cookie(cookie, None)
    page.open("#/sign-in")
    through_nextcloud(page, sign_in_with, 'document.querySelector(".shell") !== null')
    assert page.evaluate('document.querySelector(".who-name").textContent') == "alex"
    yield "Sign in with Nextcloud signs in the account connected to the Nextcloud user"

    page.cookie(cookie, None)
    servers.nextcloud_user = "nc-lou"
    page.open("#/sign-in")
    through_nextcloud(page, sign_in_with, 'document.querySelector("input[autocomplete=username]") !== null')
    assert page.evaluate('document.querySelector(".lead").textContent') == (
        "You signed in to Nextcloud as nc-lou. Choose a username to create your account here.")
    page.evaluate('{ const i = document.querySelector("input[autocomplete=username]"); i.value = "Lou";'
                  ' i.dispatchEvent(new Event("input")); document.querySelector("form").requestSubmit(); }')
    page.wait_for('document.querySelector(".shell") !== null')
    lou = next(a for a in alex.get("/api/admin/accounts").json() if a["username"] == "lou")
    assert (lou["has_password"], lou["identities"]) == (False, {"nextcloud": "nc-lou"}), lou
    yield "a new Nextcloud user chooses a username, typed in capitals and kept in lowercase, for an account with no password"

    page.open("#/profile")
    page.evaluate('[...document.querySelectorAll("button")].find((b) => b.textContent === "Disconnect from Nextcloud").click()')
    page.wait_for(f'({band}) === "Nextcloud is this account\'s only way in. Set a password first."')
    yield "Disconnect is refused while Nextcloud is the account's only way in"

    alex.put("/api/admin/settings/allow_auto_signup", json={"value": False}).raise_for_status()
    page.cookie(cookie, None)
    servers.nextcloud_user = "nc-lee"
    page.open("#/sign-in")
    through_nextcloud(page, sign_in_with, f'({band}) !== ""')
    assert page.evaluate(band) == ("No account here is connected to that Nextcloud account, and sign-up is closed."
                                   " Ask your administrator for an account."), page.evaluate(band)
    shown = page.evaluate('document.querySelector(".card").textContent')
    assert "null" not in shown, shown
    assert "lee" not in {a["username"] for a in alex.get("/api/admin/accounts").json()}
    alex.put("/api/admin/settings/allow_auto_signup", json={"value": True}).raise_for_status()
    yield "with sign-up closed, a Nextcloud user with no account is told to ask the administrator"

    servers.nextcloud_denies = True
    page.open("#/sign-in")
    through_nextcloud(page, sign_in_with, f'({band}) !== ""')
    shown = page.evaluate(f'[{band}, [...document.querySelectorAll(".card a")].map((a) => a.textContent.trim())]')
    assert shown == ["Nextcloud did not sign you in.", ["Try again", "Back to signing in"]], shown
    servers.nextcloud_denies = False
    yield "a refusal at Nextcloud is said, with Try again and the way back"

    page.cookie(cookie, signed_in("sam", "Another-Horse-77-Battery?").cookies[cookie])
    servers.nextcloud_user = "nc-alex"
    page.open("#/profile")
    through_nextcloud(page, "Connect to Nextcloud", f'({band}) !== ""')
    assert page.evaluate(band) == "That Nextcloud account is connected to another account here.", page.evaluate(band)
    yield "a Nextcloud user connected to another account is refused"

    page.cookie(cookie, signed_in("alex", PASSWORD).cookies[cookie])
    page.open("#/profile")
    page.evaluate('[...document.querySelectorAll("button")].find((b) => b.textContent === "Disconnect from Nextcloud").click()')
    page.wait_for('[...document.querySelectorAll("a")].some((a) => a.textContent.trim() === "Connect to Nextcloud")'
                  ' && [...document.querySelectorAll(".note")].some((n) => n.textContent === "Disconnected from Nextcloud.")')
    assert alex.get("/api/me").json()["identities"] == {}
    yield "Disconnect removes the connection, and profile settings offer to connect again"


def nextcloud_screens(page: Page, servers: ShotServers, cookie: str, back_as: str, name, n: int) -> None:
    """Nextcloud sign-in's screens, each a PNG at NAME(screen): profile
    settings at the Account card, which holds Nextcloud; choosing a username
    as the new Nextcloud user number N; and a refusal at Nextcloud. Signs out
    for the last two, and back in with the session cookie BACK_AS."""
    page.open("#/profile")
    page.evaluate('[...document.querySelectorAll(".settings-section h2")].find((t) => t.textContent === "Account")'
                  '.parentElement.scrollIntoView()')
    page.evaluate('new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))')
    page.shot(name("profile-nextcloud"))
    page.cookie(cookie, None)
    servers.nextcloud_user = f"nc-new-{n}"
    page.open("#/sign-in")
    through_nextcloud(page, "Sign in with Nextcloud", 'document.querySelector("input[autocomplete=username]") !== null')
    page.shot(name("nextcloud-sign-up"))
    servers.nextcloud_denies = True
    page.open("#/sign-in")
    through_nextcloud(page, "Sign in with Nextcloud", 'document.querySelector(".band") !== null')
    page.shot(name("nextcloud-denied"))
    servers.nextcloud_denies = False
    page.cookie(cookie, back_as)


def chat_flows(page: Page, alex: httpx.Client, servers: ShotServers, files: dict, downloads: Path) -> Iterator[str]:
    """Goes through the chat by the page's own controls, as a person would,
    with FILES to choose and what it downloads saved into DOWNLOADS, checking
    each step against what the backend stored, and gives each step as it
    passes. A step that fails raises."""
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

    page.evaluate('document.querySelector(".picker-button").click()')
    page.wait_for('document.querySelector(".picker-loaded:not([hidden])") !== null')
    marks = page.evaluate('[...document.querySelectorAll(".picker-option")].map((o) => ['
                          ' o.querySelector(".picker-option-name").textContent,'
                          ' o.closest(".picker-group").querySelector(".picker-connection").textContent,'
                          ' !o.querySelector(".picker-loaded").hidden, o.querySelector(".picker-images") !== null])')
    page.evaluate('document.querySelector(".picker-button").click()')
    listed = [m for m in alex.get("/api/models").json()
              if m["chat"] is True or (m["chat"] is None and m["speech"] is not True)]
    assert [[name, where] for name, where, loaded, _ in marks if loaded] == [["qwen3-4b", "gateway"]], marks
    assert sorted(name for name, _, _, images in marks if images) == sorted(m["name"] for m in listed if m["images"]), marks
    yield "the picker ticks the model its server says is loaded, and shows an image on each model that reads images"

    page.size(390, 844, True)
    page.evaluate('document.querySelector(".picker-button").click()')
    page.wait_for('!document.querySelector(".picker-panel").hidden')
    covered = page.evaluate('(() => { const r = document.querySelector(".picker-panel").getBoundingClientRect();'
                            ' const title = document.querySelector(".picker-title");'
                            ' return [[r.x, r.y, r.width, r.height], [innerWidth, innerHeight],'
                            ' title.checkVisibility() && title.textContent,'
                            ' document.activeElement === document.querySelector(".picker-option[aria-checked=true]")]; })()')
    assert covered[0] == [0, 0, *covered[1]] and covered[2:] == ["Choose a model", True], covered
    page.evaluate('document.querySelector(".picker-head button").click()')
    closed = page.evaluate('[document.querySelector(".picker-panel").hidden,'
                           ' document.activeElement === document.querySelector(".picker-button")]')
    assert closed == [True, True], closed
    page.size(1280, 800, False)
    page.evaluate('document.querySelector(".picker-button").click()')
    page.wait_for('!document.querySelector(".picker-panel").hidden')
    under = page.evaluate('[document.querySelector(".picker-title").checkVisibility(),'
                          ' document.querySelector(".picker-panel").getBoundingClientRect().top'
                          ' > document.querySelector(".picker-button").getBoundingClientRect().bottom]')
    page.evaluate('document.querySelector(".picker-button").click()')
    assert under == [False, True], under
    yield ("on a phone the picker covers the screen under its heading, with the chosen model focused,"
           " and Close puts the focus back on its button; on a desktop it opens under its button, without the heading")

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

    def switchers() -> list:
        """Each switcher shown: its text, and whether each arrow can be pressed."""
        return page.evaluate('[...document.querySelectorAll(".versions")].map((v) => [v.querySelector(".versions-text").textContent,'
                             ' ...[...v.querySelectorAll("button")].map((b) => b.matches(":enabled"))])')

    def switch(selector: str, step: int, text: str) -> None:
        """Presses the arrow STEP of the switcher SELECTOR holds, and waits for it to say TEXT, its arrows unlocked."""
        page.evaluate(f"document.querySelector('{selector} .versions [data-step=\"{step}\"]').click()")
        page.wait_for(f"document.querySelector('{selector} .versions-text')?.textContent === {json.dumps(text)}"
                      f" && document.querySelector('{selector} .versions').matches(':enabled')")

    assert switchers() == [["2 / 2", True, False]], switchers()
    switch(".person", -1, "1 / 2")
    assert switchers() == [["1 / 2", False, True], ["2 / 2", True, False]], switchers()
    assert [(m["content"], m["version"]) for m in path()] == [("Hello there\nSecond line", 1), ("Hello", 2)], path()
    assert page.evaluate('document.querySelector(".person .bubble").textContent') == "Hello there\nSecond line"
    assert page.evaluate('document.activeElement === document.querySelector(\'.person .versions [data-step="1"]\')')
    switch(".reply", -1, "1 / 2")
    assert [m["version"] for m in path()] == [1, 1], path()
    page.evaluate('[...document.querySelectorAll(".person button")].find((b) => b.textContent === "Edit").click()')
    assert switchers() == [["1 / 2", False, False], ["1 / 2", False, False]], switchers()
    page.evaluate('document.querySelector("[aria-label=\'Stop editing\']").click()')
    assert switchers() == [["1 / 2", False, True], ["1 / 2", False, True]], switchers()
    first = path()
    assert reply(f'({ENTER})("Further down")') == "Reply finished."
    assert [m["message_id"] for m in path()[:2]] == [m["message_id"] for m in first] and path()[2]["content"] == "Further down", path()
    switch(".person", 1, "2 / 2")
    assert [m["content"] for m in path()] == ["Hello again", "Hello"], path()
    assert page.evaluate('document.querySelectorAll(".message").length') == 2
    yield ("a message with other versions says which it is, and its arrows show the others, stored, with what followed each;"
           " the next message continues from the one shown, and editing locks the arrows")

    page.wait_for('!document.querySelector(".meter").hidden')
    meter = page.evaluate('[document.querySelector(".meter-text").textContent, document.querySelector(".meter").title]')
    assert meter[0].endswith("/ 8.2k") and "of 8,192 tokens" in meter[1], meter
    yield "the meter counts the conversation against the model's window"

    servers.release.clear()
    page.evaluate(f'({CHOOSE})("drafter-4b")')
    page.evaluate(QUIET)
    page.evaluate(f'({ENTER})("Write the long version.")')
    page.wait_for('document.querySelector(".live .md") !== null')
    assert switchers() == [["2 / 2", False, False]], switchers()
    assert reply('document.querySelector(".composer-send").click()') == "Reply stopped."
    assert switchers() == [["2 / 2", True, False]], switchers()
    stored = path()
    assert stored[-1]["state"] == "stopped" and stored[-1]["content"] and page.evaluate(
        'document.querySelector(".stopped") !== null'), stored[-1]
    yield "Stop keeps what had arrived, marked as stopped; the arrows between versions are locked until then"

    servers.release.clear()
    page.evaluate(f'({ENTER})("Write it again, all of it.")')
    page.wait_for('document.querySelector(".live .md") !== null')
    left = page.evaluate("location.hash")
    page.evaluate('document.querySelector(".new-chat").click()')
    page.wait_for(f'location.hash === "#/chat" && document.querySelector(".entry-link[href=\'{left}\'] ~ .entry-replying")'
                  ' !== null')
    page.evaluate(f"({CHOOSE})({json.dumps(qwen)})")
    assert reply(f'({ENTER})("Meanwhile, hello.")') == "Reply finished."
    marked = page.evaluate('[...document.querySelectorAll(".entry-replying")].map((m) => m.parentElement.querySelector(".entry-link")'
                           '.getAttribute("href"))')
    replying = alex.get(f"/api/conversations/{left.rsplit('/', 1)[1]}").json()["replying"]
    assert marked == [left] and replying is True, (marked, replying)
    yield "a reply goes on when New chat is clicked, its conversation marked in the list, while another conversation is answered"

    page.evaluate(f'document.querySelector(".entry-link[href=\'{left}\']").click()')
    page.wait_for('document.querySelector(".live .md") !== null'
                  ' && document.querySelector(".composer-send").getAttribute("aria-label") === "Stop"')
    page.evaluate(QUIET)
    servers.release.set()
    page.wait_for(SAID + ' === "Reply finished."', timeout=15)
    stored = path()
    assert stored[-2]["content"] == "Write it again, all of it." and stored[-1]["state"] == "complete", stored[-2:]
    page.wait_for('document.querySelector(".entry-replying") === null')
    yield "opening it again shows the reply as it comes, and it is stored whole, the mark gone"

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

    in_bar = 'document.querySelector(".topbar .theme-buttons")'
    in_dialog = 'document.querySelector("dialog[open] .dialog-themes")'
    contrast = 'document.querySelector("dialog[open] .contrast-toggle")'
    flip = 'document.querySelector("dialog[open] .theme-toggle")'
    start = alex.get("/api/me").json()["theme"]
    alex.put("/api/me/theme", json={"theme": "dark"}).raise_for_status()
    page.size(390, 844, True)
    page.open(f"#/chat/{opened}")
    page.evaluate('document.querySelector("[aria-label=\'Conversation settings\']").click()')
    page.wait_for('document.querySelector("dialog[open]") !== null')
    phone = page.evaluate(f'[{in_bar}.checkVisibility(), {in_dialog}.checkVisibility()]')
    assert phone == [False, True], phone
    for press, theme, pressed in ((contrast, "dark-hc", "true"), (flip, "light-hc", "true"),
                                  (contrast, "light", "false"), (flip, "dark", "false")):
        page.evaluate(f'{press}.click()')
        eventually(lambda: alex.get("/api/me").json()["theme"] == theme, f"the theme stored as {theme}")
        page.wait_for(f'document.documentElement.dataset.theme === "{theme}"'
                      f' && {contrast}.getAttribute("aria-pressed") === "{pressed}"')
    page.evaluate('document.querySelector("dialog[open]").close()')
    page.open("#/profile")
    page.wait_for('document.querySelector(".topbar-panel .theme-buttons") !== null')
    screen = page.evaluate('document.querySelector(".topbar-panel .theme-buttons").checkVisibility()')
    assert screen is True, screen
    page.size(1280, 800, False)
    page.open(f"#/chat/{opened}")
    page.evaluate('document.querySelector("[aria-label=\'Conversation settings\']").click()')
    page.wait_for('document.querySelector("dialog[open]") !== null')
    desktop = page.evaluate(f'[{in_bar}.checkVisibility(), {in_dialog}.checkVisibility()]')
    page.evaluate('document.querySelector("dialog[open]").close()')
    assert desktop == [True, False], desktop
    alex.put("/api/me/theme", json={"theme": start}).raise_for_status()
    page.open(f"#/chat/{opened}")
    yield ("on a phone the chat's top bar has no theme buttons and the conversation's settings have them: high contrast"
           " turns on and off, pressed while on, light and dark keeps it, and the account keeps each; a screen's top bar"
           " keeps them; at a desktop's width they are in the top bar and not in the settings")

    page.evaluate(f'({CHOOSE})("odd-model")')
    assert reply(f'({ENTER})("Say something odd.")') == "Reply finished."
    found = page.evaluate('{ const odd = [...document.querySelectorAll(".md")].pop();'
                          ' [odd.querySelectorAll("img, script, iframe").length, odd.querySelectorAll("a").length,'
                          ' document.title, odd.textContent] }')
    assert found[:3] == [0, 0, "LMconman"] and found[3].startswith('<img src=x onerror="document.title'), found
    yield "markup and a script's address in a reply stay text"

    page.evaluate('document.querySelector(".entry.open [aria-label^=Rename]").click()')
    page.evaluate('{ const f = document.querySelector(".entry-input"); f.value = "Greetings";'
                  ' f.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); }')
    page.wait_for('document.querySelector(".entry.open") !== null'
                  ' && document.querySelector(".entry.open").textContent === "Greetings"')
    assert alex.get(f"/api/conversations/{opened}").json()["title"] == "Greetings"
    yield "Rename in the list changes the title"

    def saved(name: str) -> bytes:
        eventually(lambda: (downloads / name).exists(), f"{name} downloaded")
        return (downloads / name).read_bytes()

    def export(opener: str, format_: str) -> None:
        page.evaluate(f'{opener}.click()')
        page.wait_for('document.querySelector("dialog[open] input[value=json]") !== null')
        page.evaluate(f'document.querySelector("dialog[open] input[value={format_}]").click();'
                      ' document.querySelector("dialog[open] .button-main").click()')
        page.wait_for('document.querySelector("dialog[open]") === null')

    page.save_downloads(downloads)
    row = 'document.querySelector(".entry.open [aria-label^=Export]")'
    export(row, "json")
    whole = json.loads(saved("greetings.json"))
    stored = alex.get(f"/api/conversations/{opened}/export").json()
    assert (whole["format"], whole["version"], whole["conversations"]) == (
        "lmconman-conversations", 1, stored["conversations"]), whole
    states = [m["state"] for m in whole["conversations"][0]["messages"]]
    assert (states.count("stopped"), states.count("failed")) == (1, 1), states
    export(row, "markdown")
    text = saved("greetings.md").decode()
    assert text.startswith("# Greetings\n\n**You**, ") and "*Stopped.*" in text and "failed" not in text, text
    yield "Export in the list downloads the conversation as JSON, every version in it, or as Markdown, the path shown"

    last = path()[-1]
    export('[...document.querySelectorAll(".reply [aria-label=Export]")].pop()', "json")
    pair = json.loads(saved(f"greetings-message-{last['message_id']}.json"))["conversations"][0]["messages"]
    assert [(m["id"], m["parent"], m["role"]) for m in pair] == [
        (last["parent_id"], None, "user"), (last["message_id"], last["parent_id"], "assistant")], pair
    yield "Export under a reply downloads it with the message it answers"

    model = {m["name"]: m["model_id"] for m in alex.get("/api/models").json()}[qwen]
    long = long_chat(alex, model)
    asked = alex.get(f"/api/conversations/{long}/messages").json()
    chooser = ('(() => { const d = document.querySelector("dialog[open]"); const rows = [...d.querySelectorAll(".pick-list li")];'
               ' return { rows: rows.filter((r) => !r.hidden).map((r) => r.querySelector("strong").textContent),'
               ' ticked: rows.filter((r) => r.querySelector("input").checked).map((r) => r.querySelector("strong").textContent),'
               ' count: d.querySelector(".pick-bar .hint").textContent, off: d.querySelector(".button-main").disabled,'
               ' marks: [...d.querySelectorAll("mark")].map((m) => m.textContent) }; })()')

    def listing(opener: str, label: str) -> dict:
        page.evaluate(f'{opener}.click()')
        page.wait_for('document.querySelector("dialog[open] .section-actions") !== null')
        page.evaluate('[...document.querySelectorAll("dialog[open] .section-actions button")]'
                      f'.find((b) => b.textContent === "{label}").click()')
        page.wait_for('document.querySelectorAll("dialog[open] .pick-list li").length > 0')
        return page.evaluate(chooser)

    def searching(text: str) -> dict:
        page.evaluate('{ const i = document.querySelector("dialog[open] input[type=search]");'
                      f' i.value = {json.dumps(text)}; i.dispatchEvent(new Event("input")); }}')
        return page.evaluate(chooser)

    def tick(text: str) -> None:
        page.evaluate('[...document.querySelectorAll("dialog[open] .pick-list li")]'
                      f'.find((r) => r.querySelector("strong").textContent === {json.dumps(text)}).querySelector("input").click()')

    def downloading(name: str) -> bytes:
        page.evaluate('document.querySelector("dialog[open] .button-main").click()')
        page.wait_for('document.querySelector("dialog[open]") === null')
        return saved(name)

    page.open(f"#/chat/{long}")
    page.wait_for('document.querySelectorAll(".reply").length === 4')
    shown = listing('document.querySelectorAll(".reply [aria-label=Export]")[1]', "Choose messages")
    assert (shown["rows"], shown["ticked"], shown["count"], shown["off"]) == (
        LONG, [LONG[1]], "1 of 4 chosen", False), shown
    assert page.evaluate('document.activeElement.type') == "search"
    tick(LONG[1])
    shown = page.evaluate(chooser)
    assert (shown["count"], shown["off"]) == ("0 of 4 chosen", True), shown
    shown = searching("FERRY")
    assert shown["rows"] == [LONG[0], LONG[3]] and shown["marks"] == ["ferry", "ferry"], shown
    page.evaluate('document.querySelector("dialog[open] .pick-bar input").click()')
    assert searching("hello")["rows"] == LONG
    hints = page.evaluate('[...document.querySelectorAll("dialog[open] .choices .hint")].map((h) => h.textContent)')
    assert hints[0].startswith("The versions shown"), hints
    shown = searching("no such words")
    assert (shown["rows"], shown["count"], shown["off"]) == ([], "2 of 4 chosen", False), shown
    assert page.evaluate('[...document.querySelectorAll("dialog[open] .pick > .quiet")].map((p) => [p.hidden, p.textContent])') \
        == [[False, "Nothing matches."]]
    shown = searching("")
    assert shown["rows"] == LONG and shown["ticked"] == [LONG[0], LONG[3]], shown
    pairs = json.loads(downloading("long-one-messages.json"))["conversations"][0]
    wanted = [asked[n]["message_id"] for n in (0, 1, 6, 7)]
    assert [(m["id"], m["parent"]) for m in pairs["messages"]] == list(zip(wanted, [None, *wanted[:3]])), pairs
    yield ("Choose messages, in the export of a reply or a chat, lists each question with its reply, the reply's own"
           " ticked; the search shows those that match, marked, and keeps the ticks; those ticked are downloaded in order")

    titles = [c["title"] for c in alex.get("/api/conversations").json()]
    shown = listing('document.querySelector(".entry.open [aria-label^=Export]")', "Choose messages")
    assert shown["ticked"] == [] and shown["off"] is True, shown
    page.evaluate('document.querySelector("dialog[open]").close()')
    page.wait_for('document.querySelector("dialog[open]") === null')
    shown = listing('document.querySelector(".entry.open [aria-label^=Export]")', "Choose chats")
    assert (shown["rows"], shown["ticked"]) == (titles, ["Long one"]), shown
    assert searching("greet")["rows"] == ["Greetings"]
    tick("Greetings")
    page.evaluate('document.querySelector("dialog[open] input[value=markdown]").click()')
    both = downloading(f"lmconman-conversations-{datetime.now(timezone.utc):%Y-%m-%d}.md").decode()
    assert sorted(re.findall(r"^# (.*)$", both, re.M)) == ["Greetings", "Long one"], both[:300]
    alex.delete(f"/api/conversations/{long}").raise_for_status()
    page.open(f"#/chat/{opened}")
    page.wait_for('document.querySelector(".entry.open") !== null')
    yield "Choose chats, in a chat's export, lists every chat, that one ticked, searches their titles, and downloads those ticked in one file"

    first, second = searched_chats(alex, model)
    finding = ('(() => { const f = document.querySelector(".finder"); return {'
               ' chats: [...f.querySelectorAll(".finder-title strong")].map((t) => t.textContent),'
               ' hits: [...f.querySelectorAll(".finder-hit:not(.finder-title)")].map((b) => [b.querySelector(".finder-who").firstChild.textContent,'
               ' b.querySelector(".chip")?.textContent || null, b.querySelector("mark")?.textContent]),'
               ' count: f.querySelector("[role=status]").textContent, shown: !f.querySelector(".finder-panel").hidden }; })()')

    def look_for(text: str) -> dict:
        page.evaluate('document.querySelector(".finder [role=status]").textContent = "";'
                      f' {{ const i = document.querySelector(".finder input"); i.focus(); i.value = {json.dumps(text)};'
                      ' i.dispatchEvent(new Event("input")); }')
        page.wait_for('document.querySelector(".finder [role=status]").textContent !== ""')
        return page.evaluate(finding)

    def key(name_: str) -> None:
        page.evaluate(f'document.activeElement.dispatchEvent(new KeyboardEvent("keydown", {{ key: "{name_}", bubbles: true, cancelable: true }}))')

    reached = ('(() => { const m = document.querySelector(".message.found"); if (!m) return null;'
               ' const s = document.querySelector(".conversation").getBoundingClientRect();'
               ' const r = [...CSS.highlights.get("found")][0].getBoundingClientRect();'
               ' return [Number(m.dataset.message), r.top >= s.top && r.bottom <= s.bottom, document.activeElement === m]; })()')
    page.open("#/chat")
    middle = page.evaluate('(() => { const f = document.querySelector(".finder").getBoundingClientRect(),'
                           ' b = document.querySelector(".topbar").getBoundingClientRect();'
                           ' return Math.abs((f.left + f.right) / 2 - (b.left + b.right) / 2); })()')
    assert middle < 2, middle
    found = look_for("KESTREL")
    assert found == {"chats": ["Kestrel notes", "Birds"], "count": "2 chats", "shown": True,
                     "hits": [["You", None, "kestrel"], ["You", "another version", "kestrel"]]}, found
    old = [m for m in alex.get(f"/api/conversations/{first}/messages").json()]
    assert "kestrel" not in old[0]["content"], old
    page.evaluate('[...document.querySelectorAll(".finder-hit")].pop().click()')
    page.wait_for(f'location.hash === "#/chat/{first}" && {reached} !== null')
    shown = alex.get(f"/api/conversations/{first}/messages").json()
    assert "kestrel" in shown[0]["content"] and page.evaluate(reached) == [shown[0]["message_id"], True, True], page.evaluate(reached)
    assert page.evaluate(finding)["shown"] is False
    assert look_for("kestrel")["hits"][-1][1] is None
    yield ("the search in the middle of the top bar finds chats by their messages, in any version, and their titles, marking one"
           " in another version; picking it opens the chat in that version, at the word")

    page.evaluate('[...document.querySelectorAll(".person button")].find((b) => b.textContent === "Edit").click()')
    look_for("heron")
    page.evaluate('[...document.querySelectorAll(".finder-hit")].pop().click()')
    page.wait_for('document.querySelector(".composer .band") !== null')
    assert "another version" in band_text(page)
    page.evaluate('document.querySelector("[aria-label=\'Stop editing\']").click()')
    page.open("#/profile/files")
    found = look_for("Lagoon")
    assert found["hits"] == [["You", None, "lagoon"]], found
    key("ArrowDown")
    key("ArrowDown")
    assert page.evaluate('document.activeElement.textContent').startswith("You"), page.evaluate('document.activeElement.textContent')
    key("Escape")
    assert page.evaluate('[document.activeElement.type, document.querySelector(".finder-panel").hidden]') == ["search", True]
    found = look_for("lagoon")
    key("Enter")
    page.wait_for(f'location.hash === "#/chat/{second}" && document.querySelector(".message") !== null')
    found = look_for("no such words anywhere")
    assert (found["chats"], found["count"]) == ([], "Nothing matches."), found
    yield ("a message in another version waits while one is being edited; the search is on the settings' screens too; the arrow"
           " keys go through what is found, Escape closes it, and Enter opens the first")

    page.size(390, 844, True)
    page.open("#/chat")
    assert page.evaluate('document.querySelector(".finder").checkVisibility()') is False
    page.evaluate('document.querySelector(".menu").click()')
    page.evaluate('document.querySelector(".search-link").click()')
    box = page.evaluate('(() => { const r = document.querySelector(".finder").getBoundingClientRect();'
                        ' return [r.x, r.y, r.width, r.height, document.activeElement.type, document.querySelector(".shell").dataset.drawer]; })()')
    assert box == [0, 0, 390, 844, "search", "closed"], box
    assert look_for("kestrel")["chats"] == ["Kestrel notes", "Birds"]
    page.evaluate('document.querySelector(".finder-close").click()')
    assert page.evaluate('document.querySelector(".finder").checkVisibility()') is False
    page.evaluate('document.querySelector(".menu").click()')
    page.evaluate('document.querySelector(".search-link").click()')
    look_for("kestrel")
    page.evaluate('[...document.querySelectorAll(".finder-hit")].pop().click()')
    page.wait_for(f'location.hash === "#/chat/{first}" && {reached} !== null')
    assert page.evaluate(f'[{reached}[1], document.querySelector(".finder").checkVisibility()]') == [True, False]
    for width in (740, 1000, 1001, 1280):
        page.size(width, 800, False)
        page.open(f"#/chat/{second}")
        page.wait_for('!document.querySelector(".meter").hidden')
        fits = page.evaluate('(() => { const [p, f, e] = [".picker-button", ".finder", ".topbar-end"].map((s) => document.querySelector(s));'
                             ' const r = (x) => x.getBoundingClientRect(); const inBar = f.checkVisibility();'
                             ' return [inBar, document.querySelector(".search-link").checkVisibility(), r(p).width >= 150,'
                             ' r(p).right <= (inBar ? r(f).left : r(e).left), !inBar || r(f).right <= r(e).left, r(e).right <= innerWidth]; })()')
        assert fits == [width > 1000, width <= 1000, True, True, True, True], (width, fits)
    for chat in (first, second):
        alex.delete(f"/api/conversations/{chat}").raise_for_status()
    page.open(f"#/chat/{opened}")
    page.wait_for('document.querySelector(".entry.open") !== null')
    yield "on a phone, Search in the list opens the search over the whole screen, Close closes it, and picking opens the chat at the word; a narrow window has the same, and at every width the model picker keeps its room"

    page.evaluate('document.querySelector(".entry.open [aria-label^=Delete]").click()')
    page.wait_for('document.querySelector("dialog[open] .button-danger") !== null')
    focused = page.evaluate('document.activeElement.textContent')
    assert focused == "Cancel", focused
    page.evaluate('document.querySelector("dialog[open] .button-danger").click()')
    page.wait_for('location.hash === "#/chat" && document.querySelector(".entry.open") === null')
    gone = alex.get(f"/api/conversations/{opened}")
    assert gone.status_code >= 400 and gone.json()["error"] == "no_such_conversation", gone.text
    yield "Delete asks first, with Cancel holding the focus, and the conversation goes"

    page.open("#/profile")
    page.choose_files(".settings input[type=file]", [downloads / "greetings.json"])
    page.wait_for('[...document.querySelectorAll(".note")].some((n) => n.textContent === "Imported 1 conversation.")')
    def shape(messages: list[dict]) -> list[dict]:
        at = {m["id"]: n for n, m in enumerate(messages)}
        return [{**m, "id": at[m["id"]], "parent": at.get(m["parent"])} for m in messages]

    [back] = [c for c in alex.get("/api/conversations").json() if c["title"] == "Greetings"]
    copy = alex.get(f"/api/conversations/{back['conversation_id']}/export").json()["conversations"]
    assert shape(copy[0]["messages"]) == shape(whole["conversations"][0]["messages"]), copy
    assert page.evaluate('[...document.querySelectorAll(".entry-link")].map((a) => a.textContent).includes("Greetings")')
    scrolls = page.evaluate('[document.scrollingElement.scrollHeight - document.scrollingElement.clientHeight,'
                            ' document.querySelector(".settings").scrollHeight > document.querySelector(".settings").clientHeight]')
    assert scrolls == [0, True], scrolls
    yield ("the conversation deleted comes back from its JSON in profile settings, every message as it was, and is"
           " listed; the settings scroll, and the page itself does not")

    count = len(alex.get("/api/conversations").json())
    page.choose_files(".settings input[type=file]", [downloads / "greetings.md"])
    page.wait_for('document.querySelector(".settings .band") !== null')
    assert page.evaluate('document.querySelector(".settings .band").textContent') == \
        "That file is not one LMconman exported as JSON, or it was changed after."
    assert len(alex.get("/api/conversations").json()) == count
    page.evaluate('[...document.querySelectorAll(".settings button")].find((b) => b.textContent === "Export as JSON").click()')
    everything = json.loads(saved(f"lmconman-conversations-{datetime.now(timezone.utc):%Y-%m-%d}.json"))
    assert len(everything["conversations"]) == count, everything
    page.open("#/chat")
    yield "a file not exported as JSON is refused and adds nothing; Export as JSON downloads every conversation"

    def stored_files() -> list[dict]:
        return alex.get("/api/files").json()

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

    def small_ones() -> list:
        return page.evaluate('[...document.querySelectorAll(".input, .button")].filter((e) => e.checkVisibility()).filter((e) =>'
                             ' e.matches(".input") ? parseFloat(getComputedStyle(e).fontSize) < 16'
                             ' : Math.min(e.offsetHeight, e.offsetWidth) < 40).map((e) => e.outerHTML.slice(0, 90))')

    page.size(390, 844, True)
    for size in ("small", "medium"):
        page.evaluate(f'localStorage.setItem("lmconman.textSize", "{size}")')
        for screen in (f"#/chat/{alex.get('/api/conversations').json()[0]['conversation_id']}", "#/transcribe", "#/profile",
                       "#/profile/files", "#/admin/connections", "#/admin/users"):
            page.open(screen)
            time.sleep(0.3)
            assert page.evaluate("document.documentElement.dataset.size || 'medium'") == size
            assert small_ones() == [], (size, screen, small_ones())
            assert page.evaluate("document.documentElement.scrollWidth") <= 390, (size, screen)
    page.open("#/profile/files")
    page.wait_for('document.querySelector(".file") !== null')
    page.evaluate('document.querySelector(".file").scrollIntoView({ block: "center" })')
    tapped = page.evaluate('(() => { const [row, picture, box] = [".file", ".file-preview", ".file-tick input"]'
                           '.map((s) => document.querySelector(s).getBoundingClientRect());'
                           ' const at = (x, y) => document.elementFromPoint(x, y).closest(".file-tick") !== null;'
                           ' return [at(row.left + 3, row.top + 3), at(picture.left - 3, row.bottom - 3), at(picture.left + 5, picture.top + 5),'
                           ' Math.abs(box.top + box.height / 2 - picture.top - picture.height / 2) < 1]; })()')
    assert tapped == [True, True, False, True], tapped
    page.open(f"#/chat/{alex.get('/api/conversations').json()[0]['conversation_id']}")
    page.evaluate('document.querySelector(".menu").click()')
    assert small_ones() == [], small_ones()
    gaps = page.evaluate('(() => { const r = [...document.querySelectorAll(".entry.open .entry-actions .button")].map((b) => b.getBoundingClientRect());'
                         ' return [r[1].left - r[0].right, r[2].left - r[1].right]; })()')
    assert gaps == [6, 16], gaps
    page.size(1280, 800, False)
    rows = '[".entry-actions .button", ".entry", ".topbar"].map((s) => document.querySelector(s).offsetHeight)'
    medium = page.evaluate(rows)
    assert page.evaluate('document.querySelector(".entry-actions .button").offsetWidth') == 32
    page.evaluate('document.documentElement.dataset.size = "small"')
    small = page.evaluate(rows)
    assert small[0] == 24 and all(a < b for a, b in zip(small, medium)), (small, medium)
    page.evaluate('delete document.documentElement.dataset.size')
    yield ("on a touch screen every field's text is 16 px and every button at least 40, a file's tick takes a tap beside its"
           " picture, and Delete stands apart from Export in the list; with a mouse the small buttons stay small")

    model = {m["name"]: m["model_id"] for m in alex.get("/api/models").json()}[qwen]

    def added(name: str, content: bytes) -> int:
        return alex.post("/api/files", params={"name": name}, content=content).json()["file_id"]

    def names() -> list[str]:
        return page.evaluate('[...document.querySelectorAll(".file-name")].map((n) => n.textContent)')

    def kept(filter_: str) -> list[str]:
        page.evaluate(f'document.querySelector("[data-filter={filter_}]").click()')
        assert page.evaluate(f'document.querySelector("[data-filter={filter_}]").getAttribute("aria-pressed")') == "true"
        return names()

    def confirming() -> list[str]:
        page.wait_for('document.querySelector("dialog[open] .button-danger") !== null')
        return page.evaluate('[...document.querySelectorAll("dialog[open] .dialog-body > p")].map((p) => p.textContent)')

    def settled(count: int) -> None:
        page.wait_for(f'document.querySelector("dialog[open]") === null'
                      f' && document.querySelectorAll(".file").length === {count}')

    confirm = 'document.querySelector("dialog[open] .button-danger").click()'
    alone, worded = added("alone.png", png(120, 90)), added("worded.png", png(90, 90))
    spare, spare2 = added("spare.png", png(60, 60)), added("spare2.png", png(61, 60))
    silent = conversation(alex, model, "", (alone,))
    speaking = conversation(alex, model, "Read this sign.", (worded,))
    marked = '[...document.querySelectorAll(".sidebar > .button, .sidebar-foot a")].filter((a) => a.getAttribute("aria-current")).map((a) => a.textContent)'
    page.size(390, 844, True)
    page.open("#/chat")
    page.evaluate('document.querySelector(".menu").click()')
    assert page.evaluate('[document.querySelector(".sidebar-list").nextElementSibling.textContent,'
                         ' document.querySelector(".sidebar-foot").previousElementSibling.textContent]') == ["Files", "Files"]
    page.evaluate('document.querySelector(".files-link").click()')
    page.wait_for('location.hash === "#/profile/files" && document.querySelector(".file") !== null')
    assert page.evaluate(f'[{marked}, document.querySelector(".shell").dataset.drawer]') == [["Files"], "closed"]
    page.size(1280, 800, False)
    page.evaluate('document.querySelector(".tab").click()')
    page.wait_for('document.querySelector(".tab").getAttribute("aria-current") === "page"')
    assert page.evaluate(marked) == ["alex"], page.evaluate(marked)
    yield ("Files, between the list and the foot's line, opens the Files tab and closes the list on a phone; it is marked"
           " there, and one's name on the other tabs")

    page.open("#/profile/files")
    page.wait_for('document.querySelector(".file") !== null')
    everything = stored_files()
    assert names() == [f["name"] for f in everything], names()
    summary = page.evaluate('document.querySelector(".files-total").textContent')
    assert summary.startswith(f"{len(everything)} files, "), summary
    facts = page.evaluate('[...document.querySelectorAll(".file")].map((f) => [...f.querySelectorAll(".file-facts span")].map((s) => s.textContent))')
    assert facts[names().index("alone.png")][2:] == ["Today", "in 1 message"], facts
    assert facts[names().index("spare.png")][3] == "not used in a chat", facts
    for filter_, kind in (("images", "image"), ("audio", "audio"), ("transcripts", "transcript")):
        wanted = [f["name"] for f in everything if f["kind"] == kind]
        assert wanted and kept(filter_) == wanted, (filter_, names())
    unused = [f["name"] for f in everything if f["kind"] == "image" and f["messages"] == 0]
    assert kept("unused") == unused and {"spare.png", "spare2.png"} <= set(unused), names()
    kept("all")
    page.wait_for('[...document.querySelectorAll(".file-preview img")].slice(0, 4).every((i) => i.naturalWidth > 0)')
    fetched = page.evaluate('fetch(document.querySelector("[aria-label=\'Download spare.png\']").href).then((r) => r.blob()).then((b) => b.size)')
    assert fetched == len(png(60, 60)), fetched
    yield ("profile settings' Files lists every file with its size, day and use, their number together, an image as a"
           " thumbnail; each filter keeps its own; Download gives the file")

    page.evaluate('document.querySelector("[aria-label=\'Delete alone.png\']").click()')
    lines = confirming()
    assert lines[:2] == ["alone.png", "It is in 1 message, which will no longer show it."], lines
    page.evaluate('document.querySelector("dialog[open] footer .button").click()')
    settled(len(everything))
    assert len(stored_files()) == len(everything)
    for name in ("alone.png", "worded.png"):
        page.evaluate(f'document.querySelector("[aria-label=\'Delete {name}\']").click()')
        confirming()
        page.evaluate(confirm)
        page.wait_for(f'document.querySelector("dialog[open]") === null && document.querySelector("[aria-label=\'Delete {name}\']") === null')
    assert {alone, worded}.isdisjoint(f["file_id"] for f in stored_files())
    said = '[...document.querySelectorAll(".person")].map((p) => p.innerText.trim().split("\\n")[0])'
    page.open(f"#/chat/{silent}")
    page.wait_for('document.querySelector(".person") !== null')
    assert page.evaluate(said) == ["Image deleted"], page.evaluate(said)
    page.open(f"#/chat/{speaking}")
    page.wait_for('document.querySelector(".person .bubble") !== null')
    assert page.evaluate(f'[{said}, document.querySelector(".image-deleted")]') == [["Read this sign."], None]
    yield ("deleting an image asks first, saying it is in a message, and Cancel keeps it; deleted, a message with nothing"
           " else says Image deleted, and one with text keeps the text alone")

    page.open("#/profile/files")
    page.wait_for('document.querySelector(".file") !== null')
    before = len(stored_files())
    selected = '[...document.querySelectorAll(".files-bar button")][0]'
    assert page.evaluate(f'{selected}.disabled') is True
    page.evaluate('document.querySelector("[aria-label=\'Select spare.png\']").click()')
    assert page.evaluate(f'[{selected}.disabled, document.querySelector(".files-bar input").indeterminate]') == [False, True]
    kept("transcripts")
    assert page.evaluate(f'{selected}.disabled') is True
    kept("unused")
    count = len(names())
    page.evaluate('document.querySelector(".files-bar input").click()')
    assert page.evaluate('[document.querySelector(".files-bar input").checked,'
                         ' document.querySelectorAll(".file-tick input:checked").length]') == [True, count]
    page.evaluate(f'{selected}.click()')
    lines = confirming()
    assert lines[0].startswith(f"{count} files, ") and lines[1] == "This cannot be undone.", lines
    page.evaluate(confirm)
    settled(0)
    assert page.evaluate('document.querySelector(".files").textContent') == "Every image is used in a chat."
    left = stored_files()
    assert len(left) == before - count and {spare, spare2}.isdisjoint(f["file_id"] for f in left), left
    yield ("Delete selected waits for a tick, which a filter clears; Select all ticks what the filter shows, and only"
           " those are deleted")

    own, both = added("own.png", png(70, 70)), added("both.png", png(71, 70))
    holding = conversation(alex, model, "These two", (own, both))
    sharing = conversation(alex, model, "And this one", (both,))
    offered = 'document.querySelector("dialog[open] .choice")'

    def deleting(id_: int) -> str | None:
        page.evaluate(f'document.querySelector(".entry-link[href=\'#/chat/{id_}\']").closest(".entry").querySelector("[aria-label^=Delete]").click()')
        confirming()
        return page.evaluate(f'{offered} && [{offered}.textContent, {offered}.querySelector("input").checked]')

    def gone(id_: int) -> None:
        page.evaluate(confirm)
        page.wait_for(f'document.querySelector("dialog[open]") === null'
                      f' && document.querySelector(".entry-link[href=\'#/chat/{id_}\']") === null')

    page.open("#/profile/files")
    page.wait_for('document.querySelector(".file") !== null')
    assert deleting(sharing) is None
    page.evaluate('document.querySelector("dialog[open]").close()')
    page.wait_for('document.querySelector("dialog[open]") === null')
    text, checked = deleting(holding)
    assert text.startswith("Also delete its image (") and text.endswith("No other chat uses it.") and checked is False, text
    page.evaluate(f'{offered}.querySelector("input").click()')
    gone(holding)
    page.wait_for('document.querySelector("[aria-label=\'Delete own.png\']") === null'
                  ' && document.querySelector("[aria-label=\'Delete both.png\']") !== null')
    ids = {f["file_id"] for f in stored_files()}
    assert own not in ids and both in ids, ids
    assert deleting(sharing)[1] is False
    gone(sharing)
    assert both in {f["file_id"] for f in stored_files()}
    alex.delete(f"/api/files/{both}").raise_for_status()
    yield ("deleting a chat offers to delete the images no other chat uses, unticked: ticked, they go and one used elsewhere"
           " stays, and the Files tab follows; left unticked, they stay; nothing is offered when there are none")

    page.open("#/transcribe")

    page.evaluate('document.querySelector(".menu").click()')
    page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
    page.evaluate('document.querySelector(".sidebar-brand").click()')
    page.wait_for('location.hash === "#/chat" && document.querySelector(".transcribe") === null'
                  ' && document.querySelector(".composer-input") !== null')
    assert page.evaluate('[document.querySelector(".shell").dataset.drawer, document.querySelector(".entry.open")]') \
        == ["closed", None]
    yield "the logo goes home, to a new chat, and closes the drawer"

    shown = ('(() => { const s = document.querySelector(".sidebar"), r = s.getBoundingClientRect();'
             ' return [s.checkVisibility(), [r.x, r.y, r.width, r.height], [innerWidth, innerHeight],'
             ' document.querySelector(".sidebar-close").checkVisibility(),'
             ' document.activeElement === document.querySelector(".entry.open .entry-link"),'
             ' document.activeElement === document.querySelector(".menu")]; })()')
    page.size(390, 844, True)
    page.open(f"#/chat/{alex.get('/api/conversations').json()[0]['conversation_id']}")
    closed = page.evaluate(shown)
    page.evaluate('document.querySelector(".menu").click()')
    page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
    covering = page.evaluate(shown)
    page.evaluate('document.querySelector(".sidebar-close").click()')
    gone = page.evaluate(shown)
    page.size(1280, 800, False)
    column = page.evaluate(shown)
    assert closed[0] is False and covering[:2] == [True, [0, 0, *covering[2]]] and covering[3:5] == [True, True], (closed, covering)
    assert gone[0] is False and gone[5] is True and page.evaluate('document.querySelector(".shell").dataset.drawer') == "closed", gone
    assert column[0] is True and column[1][:2] == [0, 0] and column[1][3] == column[2][1] and column[3] is False, column
    yield ("on a phone the list is hidden until the menu opens it over the whole screen, under the logo and Close, with the"
           " open conversation focused, and Close hides it and puts the focus back on the menu; at a desktop's width it is"
           " a column, with no Close")

    opacities = '[...document.querySelectorAll(".entry")].map((e) => getComputedStyle(e.querySelector(".entry-actions")).opacity)'
    newest = alex.get("/api/conversations").json()[0]["conversation_id"]
    page.point(None)
    page.open(f"#/chat/{newest}")
    shown = page.evaluate(f'[{opacities}, [...document.querySelectorAll(".entry")].every((e) =>'
                          ' e.querySelector(".entry-link").getBoundingClientRect().width === e.getBoundingClientRect().width)]')
    assert set(shown[0]) == {"0"} and shown[1] is True, shown
    page.point(".entry:not(.open)")
    page.wait_for(f'{opacities}.filter((o) => o === "1").length === 1')
    assert page.evaluate('getComputedStyle(document.querySelector(".entry:not(.open) .entry-actions")).opacity') == "1"
    page.point(None)
    page.size(390, 844, True)
    page.open(f"#/chat/{newest}")
    touched = page.evaluate(f'[{opacities}, [...document.querySelectorAll(".entry")].map((e) => e.classList.contains("open"))]')
    assert [o == "1" for o in touched[0]] == touched[1] and touched[1].count(True) == 1, touched
    page.size(1280, 800, False)
    page.open("#/chat")
    link = 'document.querySelector(".new-chat").nextElementSibling'
    assert page.evaluate(f'{link}.textContent') == "Transcribe"
    page.evaluate(f'{link}.click()')
    page.wait_for(f'location.hash === "#/transcribe" && document.querySelector(".transcribe") !== null'
                  f' && {link}.getAttribute("aria-current") === "page"')
    page.evaluate('document.querySelector(".new-chat").click()')
    page.wait_for(f'location.hash === "#/chat" && {link}.getAttribute("aria-current") === null')
    yield ("the list's buttons are hidden, the open row's too, a title its row's width, and show over a row pointed at;"
           " on a touch screen the open row's show; Transcribe, under New chat, opens its screen and is marked")

    in_line = 'document.querySelector(".live .in-line")'
    lined = alex.post("/api/admin/connections", json={"name": "line", "base_url": "http://queued.example.lan/v1"})
    lined.raise_for_status()
    alex.post(f"/api/connections/{lined.json()['connection_id']}/check").raise_for_status()
    servers.release.clear()
    page.open("#/chat")
    page.evaluate(f'({CHOOSE})("queued-model")')
    page.evaluate(QUIET)
    page.evaluate(f'({ENTER})("Am I in line?")')
    page.wait_for(f'{in_line}?.textContent === "In line, 2 ahead" && !{in_line}.hidden'
                  ' && document.querySelector(".live .writing").hidden')
    servers.release.set()
    page.wait_for(SAID + ' === "Reply finished."')
    assert page.evaluate('[...document.querySelectorAll(".reply .md")].pop().textContent') == "Your turn."
    alex.delete(f"/api/connections/{lined.json()['connection_id']}").raise_for_status()
    yield "a server that keeps a line says a reply's place, shown in place of the line being written, and it comes at its turn"

    def laptop() -> dict:
        return next(c for c in alex.get("/api/admin/connections").json() if c["name"] == "laptop")

    def chats_to_laptop() -> int:
        return len([r for r in servers.requests if r.url.host == "laptop.example.lan" and r.url.path == "/v1/chat/completions"])

    page.open("#/admin/connections")
    page.wait_for('document.querySelector("[aria-label=\'Edit: laptop\']") !== null')
    page.evaluate('document.querySelector("[aria-label=\'Edit: laptop\']").click()')
    page.wait_for('document.querySelector("dialog[open] h2")?.textContent === "laptop"')
    page.evaluate('{ const d = document.querySelector("dialog[open]");'
                  ' const l = [...d.querySelectorAll("label")].find((x) => x.textContent === "Requests at a time");'
                  ' const e = document.getElementById(l.htmlFor); e.value = "1"; e.dispatchEvent(new Event("input"));'
                  ' d.querySelector(".button-main").click(); }')
    eventually(lambda: laptop()["requests_at_a_time"] == 1, "requests at a time stored as 1")
    page.wait_for('document.querySelector("dialog[open]") === null')
    servers.release.clear()
    before = chats_to_laptop()
    holder = signed_in("alex", PASSWORD)
    drafter = next(m["model_id"] for m in alex.get("/api/models").json() if m["name"] == "drafter-4b")
    first = threading.Thread(target=conversation, args=(holder, drafter, "The long version, please."))
    first.start()
    eventually(lambda: chats_to_laptop() == before + 1, "the first reply sent to the laptop")
    page.open("#/chat")
    page.evaluate(f'({CHOOSE})("drafter-4b")')
    page.evaluate(QUIET)
    page.evaluate(f'({ENTER})("And mine?")')
    page.wait_for(f'{in_line}?.textContent === "In line, 1 ahead" && !{in_line}.hidden')
    assert chats_to_laptop() == before + 1
    servers.release.set()
    page.wait_for(SAID + ' === "Reply finished."', timeout=15)
    first.join(10)
    assert chats_to_laptop() == before + 2 and not first.is_alive()
    found = laptop()
    alex.put(f"/api/connections/{found['connection_id']}",
             json={"name": "laptop", "base_url": found["base_url"], "protocol": found["protocol"],
                   "connect_timeout": found["connect_timeout"], "answer_timeout": found["answer_timeout"],
                   "requests_at_a_time": None}).raise_for_status()
    yield ("Requests at a time, set to 1 in a connection's form, keeps a second reply in LMconman's own line,"
           " its place shown, until the first is done")


def main(out: Path, only_flows: bool = False) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scratch.require()
    scratch.rebuild()
    config = configuration.load()
    config = replace(
        config, server=replace(config.server, public_url=BASE),
        auth=replace(config.auth, cookie_secure=False, nextcloud_login=True, state_secret="made-up-state-secret"),
        nextcloud=configuration.Nextcloud(
            instance_address="http://nextcloud.example.lan",
            authorize_url=f"http://localhost:{PORT}/made-up-nextcloud/authorize",
            token_url="http://nextcloud.example.lan/apps/oauth2/api/v1/token",
            profile_url="http://nextcloud.example.lan/ocs/v2.php/cloud/user?format=json",
            client_id=NEXTCLOUD_CLIENT_ID, client_secret=NEXTCLOUD_CLIENT_SECRET,
            redirect_uri=f"{BASE}/auth/nextcloud/callback"))
    cookie = config.auth.cookie_name
    servers = ShotServers()
    server = serve(config, servers)
    profile = out / "chromium-profile"
    shutil.rmtree(profile, ignore_errors=True)
    chromium = Chromium(profile)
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
            for step in chat_flows(page, alex, servers, files, out / "downloads"):
                print("passed:", step)
            for step in nextcloud_flows(page, cookie, servers):
                print("passed:", step)
            for step in settings_flows(page, cookie, servers):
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
        own_server(alex, "attic")
        own_server(account("lee"), "desk")
        connect_nextcloud(alex, servers, "nc-alex")
        page.cookie(cookie, alex.cookies[cookie])
        newcomers = 0
        for size, (width, height, mobile) in SIZES.items():
            page.size(width, height, mobile)
            for theme in THEMES:
                page.prefer("light" if theme.startswith("light") else "dark")
                alex.put("/api/me/theme", json={"theme": theme}).raise_for_status()
                chat_screens(page, alex, servers, ids, files, lambda screen: out / f"{screen}-{theme}-{size}.png", mobile)
                settings_screens(page, lambda screen: out / f"{screen}-{theme}-{size}.png")
                newcomers += 1
                nextcloud_screens(page, servers, cookie, alex.cookies[cookie],
                                  lambda screen: out / f"{screen}-{theme}-{size}.png", newcomers)
        print(f"wrote {len(list(out.glob('*.png')))} screenshots into {out}")
    finally:
        chromium.stop()
        server.should_exit = True


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--flows"]
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    main(Path(arguments[0]), only_flows="--flows" in sys.argv)
