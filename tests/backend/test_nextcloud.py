"""Tests of signing in through Nextcloud, against the database the configuration
in LMCONMAN_CONFIG_DIR names, rebuilt before each test, with Nextcloud sign-in
turned on and a made-up Nextcloud answering in the test's own process
(fake_servers.py). The test plays the browser's part at Nextcloud: it reads the
state from the address LMconman sends the browser to, and comes back to the
callback with that state and a code the made-up Nextcloud gave. Every password
and secret is made up.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_nextcloud.py'
"""

import dataclasses
import time
import types
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import httpx

import scratch
from fake_servers import NEXTCLOUD_CLIENT_ID, NEXTCLOUD_CLIENT_SECRET, FakeServers
from lmconman import config as configuration
from lmconman import passwords, signed
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"


def setUpModule():
    scratch.require()


def query_of(location: str) -> dict:
    return {name: values[0] for name, values in parse_qs(urlsplit(location).query).items()}


class NextcloudTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch.rebuild()
        patcher = mock.patch.object(passwords, "N", 2**10)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncSetUp(self):
        base = configuration.load()
        self.config = dataclasses.replace(
            base,
            auth=dataclasses.replace(base.auth, nextcloud_login=True, state_secret="made-up-state-secret"),
            nextcloud=configuration.Nextcloud(
                instance_address="http://nextcloud.example.lan",
                authorize_url="http://nextcloud.example.lan/apps/oauth2/authorize",
                token_url="http://nextcloud.example.lan/apps/oauth2/api/v1/token",
                profile_url="http://nextcloud.example.lan/ocs/v2.php/cloud/user?format=json",
                client_id=NEXTCLOUD_CLIENT_ID, client_secret=NEXTCLOUD_CLIENT_SECRET,
                redirect_uri=f"{base.server.public_url}/auth/nextcloud/callback"))
        self.servers = FakeServers()
        self.app = self.made(self.config)
        public = urlsplit(self.config.server.public_url)
        self.origin = f"{public.scheme}://{public.netloc}"

    def made(self, config):
        """The application run with CONFIG, its requests to Nextcloud answered
        by the made-up servers."""
        app = create_app(config)
        app.state.server_transport = self.servers.transport()
        return app

    def browser(self, app=None) -> httpx.AsyncClient:
        """A client of its own, like one person's browser, keeping its own
        cookies and sending the site's own Origin."""
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app or self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        return client

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        """A client that has signed up as USERNAME with a password."""
        client = self.browser()
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        return client

    async def through_nextcloud(self, browser: httpx.AsyncClient, user: str, link: bool = False,
                                **back) -> httpx.Response:
        """BROWSER's trip to Nextcloud and back as the Nextcloud user USER:
        the start, then the callback with the state and a fresh code, its
        query changed by BACK, where None leaves a parameter out."""
        start = await browser.get("/auth/nextcloud", params={"link": "1"} if link else None)
        self.assertEqual(start.status_code, 302, start.text)
        query = {"state": query_of(start.headers["location"])["state"], "code": self.servers.nextcloud_code(user)}
        query.update(back)
        return await browser.get("/auth/nextcloud/callback",
                                 params={name: value for name, value in query.items() if value is not None})

    async def nextcloud_user(self, user: str, username: str) -> tuple[httpx.AsyncClient, dict]:
        """A client signed up through Nextcloud as USER, with USERNAME, and its
        account."""
        client = self.browser()
        await self.through_nextcloud(client, user)
        response = await client.post("/api/auth/nextcloud/sign-up", json={"username": username})
        self.assertEqual(response.status_code, 200, response.text)
        return client, response.json()

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    def assertSentBack(self, response: httpx.Response, failed: str | None = None):
        location = "/#/nextcloud" + (f"?failed={failed}" if failed else "")
        self.assertEqual((response.status_code, response.headers.get("location")), (302, location), response.text)

    def asked(self, path_end: str) -> list[httpx.Request]:
        return [r for r in self.servers.requests if r.url.path.endswith(path_end)]

    # The trip to Nextcloud and back -----------------------------------------------

    async def test_the_start_sends_the_browser_to_nextcloud_with_a_state_kept_in_a_cookie(self):
        response = await self.browser().get("/auth/nextcloud")
        self.assertEqual(response.status_code, 302)
        location = urlsplit(response.headers["location"])
        self.assertEqual(f"{location.scheme}://{location.netloc}{location.path}", self.config.nextcloud.authorize_url)
        query = query_of(response.headers["location"])
        self.assertEqual({name: query[name] for name in ("client_id", "response_type", "redirect_uri")},
                         {"client_id": NEXTCLOUD_CLIENT_ID, "response_type": "code",
                          "redirect_uri": self.config.nextcloud.redirect_uri})
        self.assertGreaterEqual(len(query["state"]), 32)
        cookie = response.headers["set-cookie"]
        for attribute in (f"{self.config.auth.cookie_name}_nextcloud_state=", "HttpOnly", "Path=/",
                          "SameSite=lax", "Max-Age=600"):
            self.assertIn(attribute, cookie)
        self.assertEqual("Secure" in cookie, self.config.auth.cookie_secure)

    async def test_the_state_must_be_the_one_kept_and_fresh(self):
        browser = self.browser()
        self.assertSentBack(await self.through_nextcloud(browser, "nc-robin", state="not-the-state"),
                            "nextcloud_state")
        start = await browser.get("/auth/nextcloud")
        stranger = self.browser()
        back = await stranger.get("/auth/nextcloud/callback", params={
            "state": query_of(start.headers["location"])["state"], "code": self.servers.nextcloud_code("nc-robin")})
        self.assertSentBack(back, "nextcloud_state")
        with mock.patch.object(signed, "time", types.SimpleNamespace(time=lambda: time.time() - 601)):
            start = await browser.get("/auth/nextcloud")
        back = await browser.get("/auth/nextcloud/callback", params={
            "state": query_of(start.headers["location"])["state"], "code": self.servers.nextcloud_code("nc-robin")})
        self.assertSentBack(back, "nextcloud_state")
        self.assertEqual(self.asked("/token"), [])

    async def test_a_refusal_at_nextcloud_and_a_nextcloud_that_fails_are_told_apart(self):
        browser = self.browser()
        self.assertSentBack(await self.through_nextcloud(browser, "nc-robin", code=None, error="access_denied"),
                            "nextcloud_denied")
        self.assertSentBack(await self.through_nextcloud(browser, "nc-robin", code=None), "nextcloud_denied")
        self.assertSentBack(await self.through_nextcloud(browser, "nc-robin", code="a-code-nextcloud-never-gave"),
                            "nextcloud_failed")
        down = self.made(dataclasses.replace(self.config, nextcloud=dataclasses.replace(
            self.config.nextcloud, token_url="http://down.example.lan/apps/oauth2/api/v1/token")))
        self.assertSentBack(await self.through_nextcloud(self.browser(down), "nc-robin"), "nextcloud_failed")
        self.assertRefused(await browser.get("/api/auth/nextcloud/verified"), 400, "nextcloud_expired")

    # Signing up and in --------------------------------------------------------------

    async def test_a_new_nextcloud_user_signs_up_with_a_username_and_no_password(self):
        browser = self.browser()
        back = await self.through_nextcloud(browser, "nc-robin")
        self.assertSentBack(back)
        self.assertIn(f"{self.config.auth.cookie_name}_nextcloud_state=", back.headers["set-cookie"])
        self.assertEqual((await browser.get("/api/auth/nextcloud/verified")).json(),
                         {"subject": "nc-robin", "intent": "sign-in"})
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-in"), 404, "no_account")
        response = await browser.post("/api/auth/nextcloud/sign-up", json={"username": "robin"})
        self.assertEqual(response.status_code, 200, response.text)
        me = response.json()
        self.assertEqual((me["username"], me["display_name"], me["role"], me["has_password"], me["identities"]),
                         ("robin", "robin", "admin", False, {"nextcloud": "nc-robin"}))
        self.assertEqual((await browser.get("/api/me")).json()["username"], "robin")
        self.assertRefused(await browser.get("/api/auth/nextcloud/verified"), 400, "nextcloud_expired")
        tokens, profiles = self.asked("/token"), self.asked("/cloud/user")
        self.assertEqual((len(tokens), len(profiles)), (1, 1))
        self.assertEqual((profiles[0].headers["authorization"], profiles[0].headers["ocs-apirequest"]),
                         ("Bearer token-nc-robin", "true"))

    async def test_a_connected_nextcloud_user_signs_in_with_the_session_cookie(self):
        await self.nextcloud_user("nc-robin", "robin")
        browser = self.browser()
        await self.through_nextcloud(browser, "nc-robin")
        response = await browser.post("/api/auth/nextcloud/sign-in")
        self.assertEqual(response.json()["username"], "robin")
        cookies = response.headers.get_list("set-cookie")
        session = next(c for c in cookies if c.startswith(f"{self.config.auth.cookie_name}="))
        for attribute in ("HttpOnly", "SameSite=strict", f"Max-Age={self.config.auth.absolute_hours * 3600}"):
            self.assertIn(attribute, session)
        handed = next(c for c in cookies if c.startswith(f"{self.config.auth.cookie_name}_nextcloud="))
        self.assertIn("Max-Age=0", handed)
        self.assertEqual((await browser.get("/api/me")).json()["identities"], {"nextcloud": "nc-robin"})

    async def test_signing_up_through_nextcloud_while_sign_up_is_closed_is_refused(self):
        alex = await self.signed_up("alex")
        await alex.put("/api/admin/settings/allow_auto_signup", json={"value": False})
        browser = self.browser()
        await self.through_nextcloud(browser, "nc-robin")
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-up", json={"username": "robin"}),
                           403, "sign_up_closed")

    async def test_a_username_taken_or_invalid_is_refused_and_the_hand_off_kept(self):
        await self.signed_up("alex")
        browser = self.browser()
        await self.through_nextcloud(browser, "nc-robin")
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-up", json={"username": "alex"}),
                           409, "username_taken")
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-up", json={"username": "Robin!"}),
                           400, "username_invalid")
        response = await browser.post("/api/auth/nextcloud/sign-up", json={"username": "robin"})
        self.assertEqual(response.status_code, 200, response.text)

    async def test_a_deactivated_account_cannot_sign_in_through_nextcloud(self):
        alex = await self.signed_up("alex")
        _, robin = await self.nextcloud_user("nc-robin", "robin")
        await alex.put(f"/api/admin/accounts/{robin['account_id']}/active", json={"active": False})
        browser = self.browser()
        await self.through_nextcloud(browser, "nc-robin")
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-in"), 403, "deactivated")

    async def test_the_hand_off_lasts_ten_minutes(self):
        browser = self.browser()
        self.assertRefused(await browser.get("/api/auth/nextcloud/verified"), 400, "nextcloud_expired")
        with mock.patch.object(signed, "time", types.SimpleNamespace(time=lambda: time.time() - 601)):
            self.assertSentBack(await self.through_nextcloud(browser, "nc-robin"))
        self.assertRefused(await browser.get("/api/auth/nextcloud/verified"), 400, "nextcloud_expired")
        self.assertRefused(await browser.post("/api/auth/nextcloud/sign-up", json={"username": "robin"}),
                           400, "nextcloud_expired")

    # Connecting one's own account -----------------------------------------------------

    async def test_connecting_and_disconnecting_an_account(self):
        alex = await self.signed_up("alex")
        self.assertSentBack(await self.through_nextcloud(alex, "nc-alex", link=True))
        self.assertEqual((await alex.get("/api/auth/nextcloud/verified")).json(),
                         {"subject": "nc-alex", "intent": "link"})
        self.assertEqual((await alex.post("/api/me/nextcloud")).json()["identities"], {"nextcloud": "nc-alex"})
        other = self.browser()
        await self.through_nextcloud(other, "nc-alex")
        self.assertEqual((await other.post("/api/auth/nextcloud/sign-in")).json()["username"], "alex")
        self.assertEqual((await alex.delete("/api/me/nextcloud")).json()["identities"], {})
        third = self.browser()
        await self.through_nextcloud(third, "nc-alex")
        self.assertRefused(await third.post("/api/auth/nextcloud/sign-in"), 404, "no_account")

    async def test_connecting_needs_a_session(self):
        browser = self.browser()
        await self.through_nextcloud(browser, "nc-alex", link=True)
        self.assertRefused(await browser.post("/api/me/nextcloud"), 401, "session_invalid")

    async def test_a_nextcloud_user_connects_to_one_account_and_an_account_to_one_nextcloud_user(self):
        alex, sam = await self.signed_up("alex"), await self.signed_up("sam")
        await self.through_nextcloud(alex, "nc-alex", link=True)
        await alex.post("/api/me/nextcloud")
        await self.through_nextcloud(sam, "nc-alex", link=True)
        self.assertRefused(await sam.post("/api/me/nextcloud"), 409, "identity_taken")
        await self.through_nextcloud(alex, "nc-other", link=True)
        self.assertRefused(await alex.post("/api/me/nextcloud"), 409, "already_linked")

    async def test_nextcloud_stays_while_it_is_the_only_way_in(self):
        robin, _ = await self.nextcloud_user("nc-robin", "robin")
        self.assertRefused(await robin.delete("/api/me/nextcloud"), 400, "last_sign_in")
        response = await robin.put("/api/me/password", json={"new_password": STRONG})
        self.assertEqual(response.json()["has_password"], True)
        self.assertEqual((await robin.delete("/api/me/nextcloud")).json()["identities"], {})

    # Turned off ----------------------------------------------------------------------

    async def test_with_nextcloud_sign_in_off(self):
        off = self.made(dataclasses.replace(
            self.config, auth=dataclasses.replace(self.config.auth, nextcloud_login=False), nextcloud=None))
        browser = self.browser(off)
        self.assertSentBack(await browser.get("/auth/nextcloud"), "nextcloud_login_off")
        self.assertSentBack(await browser.get("/auth/nextcloud/callback", params={"state": "s", "code": "c"}),
                            "nextcloud_login_off")
        self.assertRefused(await browser.get("/api/auth/nextcloud/verified"), 403, "nextcloud_login_off")
        self.assertEqual(self.servers.requests, [])


if __name__ == "__main__":
    unittest.main()
