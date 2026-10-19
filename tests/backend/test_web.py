"""Tests of the interface's files: how the backend serves them, against the
database the configuration in LMCONMAN_CONFIG_DIR names; and what they must
agree with, from the palette's script to the backend's password rules.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_web.py'
"""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import httpx

import scratch
from lmconman import app as application
from lmconman import config as configuration
from lmconman import passwords

ROOT = Path(__file__).resolve().parent.parent.parent
WEB = ROOT / "lmconman" / "web"
VENDOR = WEB / "vendor"


def setUpModule():
    scratch.require()


class ServingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch.rebuild()

    async def asyncSetUp(self):
        self.config = configuration.load()
        self.browser = httpx.AsyncClient(transport=httpx.ASGITransport(app=application.create_app(self.config)),
                                         base_url=self.config.server.public_url)
        self.addAsyncCleanup(self.browser.aclose)

    async def test_the_page_is_served_with_its_headers(self):
        page = await self.browser.get("/")
        self.assertEqual((page.status_code, page.headers["content-type"]), (200, "text/html; charset=utf-8"))
        self.assertIn('<div id="app"></div>', page.text)
        for name, value in application.PAGE_HEADERS.items():
            self.assertEqual(page.headers[name], value, name)

    async def test_its_files_are_served_by_their_types(self):
        for path, kind in (("/js/app.js", "javascript"), ("/app.css", "text/css"), ("/themes.css", "text/css"),
                           ("/vendor/source-serif-pro/SourceSerifPro-BoldIt.ttf.woff2", "font/woff2"),
                           ("/vendor/tabler-icons/outline/eye.svg", "image/svg+xml")):
            response = await self.browser.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(kind, response.headers["content-type"], path)
            self.assertEqual(response.headers.get("cache-control"), "no-cache", path)

    async def test_every_icon_the_page_names_is_served_as_an_image(self):
        page = await self.browser.get("/")
        links = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"', page.text)
        self.assertEqual(sorted(links), ["apple-touch-icon.png", "favicon.ico", "favicon.svg"])
        for link in links:
            response = await self.browser.get("/" + link)
            self.assertEqual(response.status_code, 200, link)
            self.assertTrue(response.headers["content-type"].startswith(("image/", "image/vnd")), link)
            self.assertGreater(len(response.content), 400, link)

    async def test_the_api_is_not_shadowed_and_carries_the_headers_too(self):
        options = await self.browser.get("/api/auth/options")
        self.assertEqual(options.json()["password_rules"], passwords.rules())
        self.assertEqual(options.headers["x-content-type-options"], "nosniff")
        self.assertEqual((await self.browser.get("/api/nothing-here")).status_code, 404)
        self.assertEqual((await self.browser.get("/no-such-file.js")).status_code, 404)


class AgreementTest(unittest.TestCase):
    def test_the_themes_css_is_what_the_palette_script_writes(self):
        spec = importlib.util.spec_from_file_location("derive", ROOT / "dev" / "palette" / "derive.py")
        derive = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(derive)
        self.assertEqual((WEB / "themes.css").read_text(), derive.css(),
                         "run: python3 dev/palette/derive.py --css lmconman/web/themes.css")

    def test_the_vendored_files_are_as_carried(self):
        listed = {}
        for line in (VENDOR / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            listed[name] = digest
        present = {str(p.relative_to(VENDOR)) for p in VENDOR.rglob("*") if p.is_file() and p.name != "SHA256SUMS"}
        self.assertEqual(set(listed), present)
        for name, digest in listed.items():
            self.assertEqual(hashlib.sha256((VENDOR / name).read_bytes()).hexdigest(), digest, name)

    def test_every_icon_carried_is_drawn_and_used(self):
        drawn = dict(re.findall(r'\.icon-([a-z0-9-]+) \{\s*--icon: url\("([^"]+)"\)', (WEB / "icons.css").read_text()))
        for name, path in drawn.items():
            self.assertTrue((WEB / path).is_file(), path)
        carried = {p.stem for p in (VENDOR / "tabler-icons").rglob("*.svg")} | {"nextcloud"}
        self.assertEqual(set(drawn), carried)
        scripts = "".join(p.read_text() for p in (WEB / "js").rglob("*.js"))
        for name in carried:
            self.assertIn(f'"{name}"', scripts, f"the icon {name} is carried but not used")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_checklist_counts_as_the_backend_does(self):
        samples = ["Correct-Horse-42-Battery!", "short", "Correct Horse-42-Battery!", "  Correct-Horse-42-Battery! ",
                   "AAbb123456789012", "\u00c9\u00c9\u00e9\u00e9-\u00b7-12345678901", "ABCDEFGHIJKLMNOP",
                   "\u0391\u0392\u03b1\u03b2!?3456789012345", "aa11!!AAbbbbbbbbbb", "\u0130\u0130ii##00xxxxxxxx"]
        script = ("import { checklist } from " + json.dumps((WEB / "js" / "password.js").as_uri()) + ";"
                  "const thresholds = " + json.dumps(passwords.rules()) + ";"
                  "const samples = " + json.dumps(samples) + ";"
                  "console.log(JSON.stringify(samples.map((s) => checklist(s, thresholds))));")
        out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                             check=True).stdout
        for sample, met in zip(samples, json.loads(out)):
            unmet = sorted(rule for rule, ok in met.items() if not ok)
            # The password fields take no whitespace, so the checklist has no line for it.
            self.assertEqual(unmet, sorted(set(passwords.rules_unmet(sample)) - {"spaces"}), repr(sample))


if __name__ == "__main__":
    unittest.main()
