"""Tests of finding out what a connection's models can do, against the
database the configuration in LMCONMAN_CONFIG_DIR names, rebuilt before each
test, with the made-up servers of fake_servers.py answering in the test's own
process. Every password is made up.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_find_out.py'
"""

import json
import unittest
from unittest import mock
from urllib.parse import urlsplit

import httpx

import scratch
from fake_servers import FakeServers
from lmconman import config as configuration
from lmconman import passwords
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"


def setUpModule():
    scratch.require()


class FindOutTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch.rebuild()
        patcher = mock.patch.object(passwords, "N", 2**10)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncSetUp(self):
        self.config = configuration.load()
        self.fakes = FakeServers()
        self.app = create_app(self.config)
        self.app.state.server_transport = self.fakes.transport()
        public = urlsplit(self.config.server.public_url)
        self.origin = f"{public.scheme}://{public.netloc}"
        self.alex = await self.signed_up("alex")
        self.sam = await self.signed_up("sam")

    def browser(self) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        return client

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        client = self.browser()
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        return client

    async def checked(self, name: str, base_url: str) -> int:
        """A connection the admin added and checked; its id."""
        response = await self.alex.post("/api/admin/connections", json={"name": name, "base_url": base_url})
        connection_id = response.json()["connection_id"]
        response = await self.alex.post(f"/api/admin/connections/{connection_id}/check")
        self.assertIsNone(response.json()["connection"]["check_error"], response.text)
        return connection_id

    async def find_out(self, connection_id: int) -> dict:
        response = await self.alex.post(f"/api/admin/connections/{connection_id}/find-out")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    @staticmethod
    def by_name(rows: list[dict]) -> dict:
        return {row["name"]: row for row in rows}

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_on_a_router_chat_is_found_by_testing_and_what_a_loaded_model_reports_is_recorded(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        before = self.by_name((await self.alex.get(f"/api/admin/connections/{router}/models")).json())
        self.assertEqual((before["c"]["reported_images"], before["c"]["reported_context"]), (None, None))
        found = await self.find_out(router)
        chat = {t["name"]: t["succeeded"] for t in found["tests"] if t["test"] == "chat"}
        self.assertEqual(chat, {"a": True, "b": True, "c": True})
        speech = [t for t in found["tests"] if t["test"] == "speech"]
        self.assertEqual([(t["succeeded"], t["answer"]) for t in speech], [(False, "http_404")] * 3)
        models = self.by_name(found["models"])
        self.assertEqual([models[n]["tested_chat"] for n in "abc"], [True, True, True])
        self.assertEqual([models[n]["tested_speech"] for n in "abc"], [None, None, None])
        self.assertEqual((models["c"]["reported_images"], models["c"]["reported_context"]), (True, 2048))
        seen = self.by_name((await self.sam.get("/api/models")).json())
        self.assertEqual([seen[n]["chat"] for n in "abc"], [True, True, True])
        self.assertIsNone(seen["c"]["speech"])

    async def test_the_tests_are_the_smallest_requests(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        await self.find_out(router)
        chat = [json.loads(r.content) for r in self.fakes.requests if r.url.path == "/v1/chat/completions"]
        self.assertEqual([(body["model"], body["max_completion_tokens"]) for body in chat],
                         [("a", 1), ("b", 1), ("c", 1)])
        audio = [r for r in self.fakes.requests if r.url.path == "/v1/audio/transcriptions"]
        self.assertEqual(len(audio), 3)
        self.assertIn(b"RIFF", audio[0].content)
        self.assertIn(b'name="model"', audio[0].content)

    async def test_a_plain_server_is_found_to_transcribe_and_its_failed_chat_says_why(self):
        gateway = await self.checked("gateway", "http://openai.example.lan/v1")
        found = await self.find_out(gateway)
        outcomes = {(t["name"], t["test"]): (t["succeeded"], t["answer"]) for t in found["tests"]}
        self.assertEqual(outcomes[("whisper-1", "speech")], (True, None))
        self.assertEqual(outcomes[("whisper-1", "chat")], (False, "http_404: not found"))
        models = self.by_name(found["models"])
        self.assertEqual((models["whisper-1"]["tested_speech"], models["whisper-1"]["tested_chat"]), (True, None))

    async def test_what_is_known_is_not_tested(self):
        box = await self.checked("box", "http://ollama.example.lan:11434")
        found = await self.find_out(box)
        self.assertEqual([(t["name"], t["test"]) for t in found["tests"]], [("old-model", "chat")])
        self.assertFalse(found["tests"][0]["succeeded"])
        llama = await self.checked("pi", "http://llama.example.lan:8080/v1")
        model = (await self.alex.get(f"/api/admin/connections/{llama}/models")).json()[0]
        await self.alex.put(f"/api/admin/models/{model['model_id']}", json={"speech": False})
        found = await self.find_out(llama)
        self.assertEqual([(t["test"], t["succeeded"]) for t in found["tests"]], [("chat", True)])
        self.assertEqual((await self.find_out(llama))["tests"], [])

    async def test_one_model_is_found_out_alone(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        models = self.by_name((await self.alex.get(f"/api/admin/connections/{router}/models")).json())
        response = await self.alex.post(f"/api/admin/connections/{router}/find-out",
                                        json={"model_id": models["b"]["model_id"]})
        self.assertEqual(response.status_code, 200, response.text)
        found = response.json()
        self.assertEqual([(t["name"], t["test"]) for t in found["tests"]], [("b", "chat"), ("b", "speech")])
        tested = self.by_name(found["models"])
        self.assertEqual([tested[n]["tested_chat"] for n in "abc"], [None, True, None])
        gateway = await self.checked("gateway", "http://openai.example.lan/v1")
        elsewhere = (await self.alex.get(f"/api/admin/connections/{gateway}/models")).json()[0]["model_id"]
        self.assertRefused(await self.alex.post(f"/api/admin/connections/{router}/find-out",
                                                json={"model_id": elsewhere}), 404, "no_such_model")

    async def test_a_member_cannot_find_out(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        self.assertRefused(await self.sam.post(f"/api/admin/connections/{router}/find-out"), 403, "not_admin")
        self.assertEqual([r for r in self.fakes.requests if r.url.path == "/v1/chat/completions"], [])

    async def test_a_connection_never_checked_has_no_protocol_to_test_with(self):
        response = await self.alex.post("/api/admin/connections",
                                        json={"name": "new", "base_url": "http://router.example.lan/v1"})
        connection_id = response.json()["connection_id"]
        self.assertRefused(await self.alex.post(f"/api/admin/connections/{connection_id}/find-out"),
                           400, "protocol_unknown")


if __name__ == "__main__":
    unittest.main()
