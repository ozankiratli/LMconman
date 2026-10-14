#!/usr/bin/env python3
"""Screenshots of the interface, to look at rather than read.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py OUT_DIR
    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/shots.py --flows OUT_DIR

With --flows, it takes no screenshots, and goes through signing in, out and
up, and a first password, by the page's own forms, printing each step that
passed and stopping at the first that fails.

It rebuilds the scratch database the configuration names, serves the
application with Uvicorn on 127.0.0.1:8644 within this process, makes two
accounts through the API, and drives the Chromium installed on the machine,
headless, with a profile of its own under OUT_DIR, through its DevTools
protocol over a pipe rather than a port. It writes one PNG per screen, theme
and width into OUT_DIR, and stops the Chromium it started, by its process.

The screens are what each stage of the frontend adds; the device asks for
reduced motion, so that each shot is the screen at rest.
"""

import base64
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "backend"))

import scratch  # noqa: E402
from lmconman import config as configuration  # noqa: E402
from lmconman.app import create_app  # noqa: E402

PORT = 8644
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "Correct-Horse-42-Battery!"
THEMES = ["dark", "light", "dark-hc", "light-hc"]
SIZES = {"desktop": (1280, 800, False), "phone": (390, 844, True)}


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
             "--hide-scrollbars", "--mute-audio", "about:blank"],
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


def serve(config) -> uvicorn.Server:
    """The application, on PORT, in a thread of its own."""
    server = uvicorn.Server(uvicorn.Config(create_app(config), host="127.0.0.1", port=PORT, log_level="warning"))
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


def main(out: Path, only_flows: bool = False) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scratch.require()
    scratch.rebuild()
    config = configuration.load()
    config = replace(config, server=replace(config.server, public_url=BASE),
                     auth=replace(config.auth, cookie_secure=False))
    cookie = config.auth.cookie_name
    server = serve(config)
    chromium = Chromium(out / "chromium-profile")
    print(f"serving on {BASE}; chromium is process {chromium.process.pid}")
    try:
        alex = account("alex")
        sam = account("sam", admin=alex)
        page = Page(chromium)
        if only_flows:
            for step in flows(page):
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
        print(f"wrote {len(list(out.glob('*.png')))} screenshots into {out}")
    finally:
        chromium.stop()
        server.should_exit = True


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--flows"]
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    main(Path(arguments[0]), only_flows="--flows" in sys.argv)
