#!/usr/bin/env python3
"""Takes the website's screenshots, into site/images/.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python dev/render/site.py

and, to look at the website itself, every page in the four themes at a desktop's and a
phone's width, as PNGs in OUT_DIR:

    .venv/bin/python dev/render/site.py --look OUT_DIR

The first rebuilds the scratch database and serves the application on 127.0.0.1:8644, as
shots.py does and with its means. Everything in the pictures is made up: the people, the
machines, the models and the chats. Run it again when a screen it shows changes. Each
picture is a WebP at twice its size on the page, dark and light.

The second builds the website into a folder under OUT_DIR, serves that on 8644, and stops
when a page is wider than the screen or asks for anything that is not there.
"""

import base64
import http.server
import subprocess
import sys
import tempfile
import threading
from dataclasses import replace
from functools import partial
from pathlib import Path

import httpx
import shots
from shots import BASE, PORT, ROOT, SIZES, THEMES, Chromium, Held, Page, chunks, configuration, scratch

IMAGES = ROOT / "site" / "images"
DESKTOP, PHONE = (1200, 760), (390, 844)
QUALITY = 82
REPLY = """Here is a plan for **three days** on the coast, with *time to rest* each afternoon.

1. Walk the old harbor, and take the ferry at `10:15`.
2. Rent bikes for the cliff road:
   - bring water
   - start before noon
3. Spend the last morning at the maritime museum.

| Day | Distance | Pace |
|:----|---------:|:----:|
| 1 | 6 km | easy |
| 2 | 24 km | steady |
| 3 | 2 km | slow |

Shall I look for places to eat along the way?
"""
# The made-up servers, and what is set of each of their models: whether it chats, reads
# images and transcribes, and its window.
MODELS = {
    "desktop": {"listener-3b": (False, False, True, None), "planner-8b": (True, False, False, 8192),
                "reader-12b": (True, True, False, 32768)},
    "laptop": {"drafter-4b": (True, False, False, 4096)},
    "workstation": {"sketch-2b": (True, True, False, 8192), "storyteller-7b": (True, False, False, 16384)},
}
# The custom theme shown, over dark and over light: a color by its name in the page.
CUSTOM = {"dark": {"bg": "#2b1f33", "surface": "#35263f", "surface2": "#46334f", "accent": "#ffb4d9", "action": "#9ad14b"},
          "light": {"bg": "#fbf3e6", "surface": "#fffaf1", "surface2": "#f0e2c8", "accent": "#8a3d14", "action": "#2f8f83"}}
CHATS = (("Book list for winter", 9), ("Names for the new kitten", 6), ("Fix the squeaky door", 4),
         ("Questions for the plumber", 2), ("Recipe for lentil soup", 1))


class SiteServers(shots.ShotServers):
    """The model servers of MODELS, each answering as llama.cpp, with REPLY."""

    def _server(self, name: str, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": model, "object": "model", "owned_by": "llamacpp",
                 "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}}
                for model in MODELS[name]]})
        if request.url.path == "/v1/chat/completions" and request.method == "POST":
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  stream=Held(chunks("", REPLY)))
        return self.llama(request)

    def workstation(self, request: httpx.Request) -> httpx.Response:
        return self._server("workstation", request)

    def laptop(self, request: httpx.Request) -> httpx.Response:
        return self._server("laptop", request)

    def desktop(self, request: httpx.Request) -> httpx.Response:
        return self._server("desktop", request)


def size(page: Page, width: int, height: int, mobile: bool) -> None:
    """PAGE at WIDTH by HEIGHT, drawn at twice that."""
    page.size(width, height, mobile)
    page.send("Emulation.setDeviceMetricsOverride",
              {"width": width, "height": height, "deviceScaleFactor": 2, "mobile": mobile})


def picture(page: Page, name: str) -> None:
    page.evaluate("document.fonts.ready.then(() => new Promise((done) =>"
                  " requestAnimationFrame(() => requestAnimationFrame(done))))")
    shot = page.send("Page.captureScreenshot", {"format": "webp", "quality": QUALITY})
    (IMAGES / f"{name}.webp").write_bytes(base64.b64decode(shot["data"]))


def setup(alex: httpx.Client) -> int:
    """ALEX's connections and chats; the id of the chat that is shown."""
    for name in MODELS:
        alex.post("/api/admin/connections",
                  json={"name": name, "base_url": f"http://{name}.example.lan:8080/v1"}).raise_for_status()
    alex.post("/api/admin/connections/check-all").raise_for_status()
    ids = {m["name"]: m["model_id"] for m in alex.get("/api/models").json()}
    for models in MODELS.values():
        for model, (chat, images, speech, context) in models.items():
            alex.put(f"/api/models/{ids[model]}", json={
                "chat": chat, "images": images, "speech": speech, "context": context}).raise_for_status()
    planner = ids["planner-8b"]
    for title, days in CHATS:
        made = alex.post("/api/conversations", json={"title": title, "model_id": planner}).json()
        scratch.owner_query("UPDATE conversations SET updated_at = now() - %s::interval WHERE conversation_id = %s"
                            " RETURNING conversation_id", f"{days} days", made["conversation_id"])
    return shots.conversation(alex, planner, "Plan three days on the coast for me, gently paced.")


def take() -> None:
    scratch.require()
    scratch.rebuild()
    IMAGES.mkdir(parents=True, exist_ok=True)
    config = configuration.load()
    config = replace(config, server=replace(config.server, public_url=BASE),
                     auth=replace(config.auth, cookie_secure=False, nextcloud_login=False))
    server = shots.serve(config, SiteServers())
    with tempfile.TemporaryDirectory() as profile:
        chromium = Chromium(Path(profile))
        try:
            alex = shots.account("alex")
            chat = setup(alex)
            page = Page(chromium)
            page.cookie(config.auth.cookie_name, alex.cookies[config.auth.cookie_name])
            for theme in ("dark", "light"):
                page.prefer(theme)
                alex.put("/api/me/theme", json={"theme": theme}).raise_for_status()

                size(page, *DESKTOP, False)
                page.open(f"#/chat/{chat}")
                page.wait_for('!document.querySelector(".meter").hidden')
                picture(page, f"chat-{theme}")
                page.open("#/admin/connections")
                page.wait_for('document.querySelector(".model-table") !== null')
                picture(page, f"connections-{theme}")
                page.open("#/profile/appearance")
                page.evaluate('document.querySelector(".switch-input").click()')
                page.wait_for('document.querySelector(".contrast-toggle").disabled')
                for color, value in CUSTOM[theme].items():
                    page.evaluate(f'document.querySelector("[data-color={color}]").click()')
                    page.evaluate('{ const i = document.querySelector(".color-picker [type=text]");'
                                  f' i.value = "{value}"; i.dispatchEvent(new Event("input")); }}')
                    page.evaluate('document.querySelector("dialog .button-main").click()')
                    page.wait_for('document.querySelector("dialog") === null')
                page.evaluate('document.activeElement.blur()')
                picture(page, f"appearance-{theme}")
                page.evaluate('[...document.querySelectorAll(".settings button")]'
                              '.find((b) => b.textContent === "Reset all colors").click()')
                page.evaluate('document.querySelector(".switch-input").click()')
                page.wait_for('!document.querySelector(".contrast-toggle").disabled')

                size(page, *PHONE, True)
                page.open(f"#/chat/{chat}")
                page.wait_for('!document.querySelector(".meter").hidden')
                picture(page, f"phone-chat-{theme}")
                page.evaluate('document.querySelector(".menu").click()')
                page.wait_for('document.querySelector(".shell").dataset.drawer === "open"')
                picture(page, f"phone-list-{theme}")
        finally:
            chromium.stop()
            server.should_exit = True
    for path in sorted(IMAGES.glob("*.webp")):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")


def look(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    built = out / "website"
    subprocess.run(["node", "dev/tools/build_site.mjs", str(built.resolve())], cwd=ROOT, check=True)
    missing = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_request(self, code="-", size="-"):
            if int(code) >= 400:
                missing.append(f"{self.path}: {int(code)}")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=str(built)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as profile:
        chromium = Chromium(Path(profile))
        try:
            page = Page(chromium)
            page.prefer("light")
            # Every page of the manual at both widths, for its width alone.
            for path in sorted((built / "manual").glob("*.html")):
                for width, height, mobile in SIZES.values():
                    page.size(width, height, mobile)
                    page.loads += 1
                    page.send("Page.navigate", {"url": f"{BASE}/manual/{path.name}?load={page.loads}"})
                    page.wait_for(f'location.search === "?load={page.loads}" && document.readyState === "complete"')
                    wide = page.evaluate("document.documentElement.scrollWidth")
                    assert wide <= width, f"{path.name} is {wide} wide at {width}"
            # The button a phone has for the contents, and an arrow in them.
            page.evaluate('document.querySelector(".contents-button").click()')
            page.evaluate('document.querySelector(".contents details:not([open]) > summary").click()')
            page.shot(out / "contents-phone.png")
            for name in ("index", "manual/index", "manual/installer-recommended"):
                for width_name, (width, height, mobile) in SIZES.items():
                    page.size(width, height, mobile)
                    for theme in THEMES:
                        page.loads += 1
                        page.send("Page.navigate", {"url": f"{BASE}/{name}.html?load={page.loads}"})
                        page.wait_for(f'location.search === "?load={page.loads}" && document.readyState === "complete"')
                        if name == "index" and width_name == "desktop" and theme == "dark":
                            assert page.evaluate("document.documentElement.dataset.theme") == "dark", "it starts dark"
                        # By the page's own buttons, which the next page has to remember.
                        light, high = theme.startswith("light"), theme.endswith("-hc")
                        page.evaluate(f"""{{ const now = () => document.documentElement.dataset.theme;
                            if (now().startsWith("light") !== {str(light).lower()}) document.getElementById("light-dark").click();
                            if (now().endsWith("-hc") !== {str(high).lower()}) document.getElementById("contrast").click(); }}""")
                        assert page.evaluate("document.documentElement.dataset.theme") == theme
                        page.evaluate('document.querySelectorAll("img").forEach((i) => { i.loading = "eager"; })')
                        page.wait_for('[...document.images].filter((i) => i.offsetParent).every((i) => i.complete && i.naturalWidth)')
                        wide = page.evaluate("document.documentElement.scrollWidth")
                        assert wide <= width, f"{name} is {wide} wide on a {width_name}"
                        page.shot(out / f"{name.replace('/', '-')}-{theme}-{width_name}.png")
                        if theme in ("dark", "light") and name == "index":
                            full = page.evaluate("document.documentElement.scrollHeight")
                            whole = page.send("Page.captureScreenshot", {
                                "format": "png", "captureBeyondViewport": True,
                                "clip": {"x": 0, "y": 0, "width": width, "height": full, "scale": 0.6 if not mobile else 0.5}})
                            (out / f"{name}-{theme}-{width_name}-whole.png").write_bytes(base64.b64decode(whole["data"]))
        finally:
            chromium.stop()
            server.shutdown()
    assert not missing, f"asked for and not there: {missing}"
    print(f"wrote {len(list(out.glob('*.png')))} screenshots into {out}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        take()
    elif len(sys.argv) == 3 and sys.argv[1] == "--look":
        look(Path(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
