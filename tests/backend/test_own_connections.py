"""Tests of an account's own connections, against the database the
configuration in LMCONMAN_CONFIG_DIR names, rebuilt before each test, with the
made-up servers of fake_servers.py answering in the test's own process. Every
password is made up.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_own_connections.py'
"""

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
LLAMA = "http://llama.example.lan:8080/v1"
QWEN = "../models/qwen3-4b-Q4_K_M.gguf"


def setUpModule():
    scratch.require()


class OwnConnectionsTest(unittest.IsolatedAsyncioTestCase):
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
        self.kim = await self.signed_up("kim")

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        return client

    async def added(self, client: httpx.AsyncClient, scope: str, name: str, base_url: str) -> int:
        """A connection CLIENT added under SCOPE, admin or own, and checked; its id."""
        response = await client.post(f"/api/{scope}/connections", json={"name": name, "base_url": base_url})
        self.assertEqual(response.status_code, 200, response.text)
        connection_id = response.json()["connection_id"]
        response = await client.post(f"/api/connections/{connection_id}/check")
        self.assertIsNone(response.json()["connection"]["check_error"], response.text)
        return connection_id

    async def model_of(self, client: httpx.AsyncClient, connection_id: int) -> int:
        return (await client.get(f"/api/connections/{connection_id}/models")).json()[0]["model_id"]

    async def chat(self, client: httpx.AsyncClient, model_id: int) -> httpx.Response:
        return await client.post("/api/conversations", json={"title": "", "model_id": model_id})

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_a_member_adds_checks_and_uses_a_server_of_their_own(self):
        household = await self.added(self.alex, "admin", "router", "http://router.example.lan/v1")
        mine = await self.added(self.sam, "own", "attic", LLAMA)
        self.assertEqual([c["connection_id"] for c in (await self.sam.get("/api/own/connections")).json()], [mine])
        self.assertEqual([c["connection_id"] for c in (await self.alex.get("/api/admin/connections")).json()],
                         [household])
        self.assertEqual((await self.kim.get("/api/own/connections")).json(), [])
        listed = (await self.sam.get("/api/models")).json()
        self.assertEqual([(m["connection_id"], m["name"], m["own"]) for m in listed],
                         [(household, "a", False), (household, "b", False), (household, "c", False),
                          (mine, QWEN, True)])
        self.assertEqual([m["name"] for m in (await self.kim.get("/api/models")).json()], ["a", "b", "c"])
        qwen = await self.model_of(self.sam, mine)
        response = await self.chat(self.sam, qwen)
        self.assertEqual(response.status_code, 200, response.text)
        chat = response.json()["conversation_id"]
        response = await self.sam.post(f"/api/conversations/{chat}/messages", json={"content": "Hi"})
        self.assertEqual(response.status_code, 200, response.text)
        replies = [m for m in (await self.sam.get(f"/api/conversations/{chat}/messages")).json()
                   if m["role"] == "assistant"]
        self.assertEqual([(m["content"], m["connection_name"]) for m in replies], [("Hello", "attic")])
        self.assertRefused(await self.chat(self.kim, qwen), 404, "no_such_model")
        self.assertRefused(await self.chat(self.alex, qwen), 404, "no_such_model")

    async def test_no_one_else_manages_a_members_server(self):
        household = await self.added(self.alex, "admin", "router", "http://router.example.lan/v1")
        mine = await self.added(self.sam, "own", "pi", LLAMA)
        qwen = await self.model_of(self.sam, mine)
        change = {"name": "x", "base_url": LLAMA, "connect_timeout": 5, "answer_timeout": 5, "requests_at_a_time": None}
        for other in (self.kim, self.alex):
            for response in (await other.put(f"/api/connections/{mine}", json=change),
                             await other.put(f"/api/connections/{mine}/key", json={"api_key": None}),
                             await other.get(f"/api/connections/{mine}/models"),
                             await other.post(f"/api/connections/{mine}/check"),
                             await other.post(f"/api/connections/{mine}/find-out"),
                             await other.delete(f"/api/connections/{mine}")):
                self.assertRefused(response, 404, "no_such_connection")
            for response in (await other.put(f"/api/models/{qwen}", json={"context": 8}),
                             await other.put(f"/api/models/{qwen}/enabled", json={"enabled": False}),
                             await other.delete(f"/api/models/{qwen}")):
                self.assertRefused(response, 404, "no_such_model")
        self.assertRefused(await self.sam.get(f"/api/connections/{household}/models"), 403, "not_admin")
        self.assertRefused(await self.sam.post("/api/admin/connections/check-all"), 403, "not_admin")
        self.assertEqual([c["connection_id"] for c in (await self.sam.get("/api/own/connections")).json()], [mine])

    async def test_the_owner_changes_tests_and_checks_their_servers(self):
        mine = await self.added(self.sam, "own", "pi", LLAMA)
        vision = await self.added(self.sam, "own", "vision", "http://vision.example.lan/v1")
        response = await self.sam.put(f"/api/connections/{mine}",
                                      json={"name": "desk", "base_url": LLAMA, "connect_timeout": 7,
                                            "answer_timeout": 70, "requests_at_a_time": None})
        self.assertEqual(response.status_code, 200, response.text)
        found = await self.sam.post(f"/api/connections/{vision}/find-out", json={"guess": 4096})
        self.assertEqual(found.status_code, 200, found.text)
        self.assertLessEqual({("sees", "images"), ("sees", "context")},
                             {(t["name"], t["test"]) for t in found.json()["tests"]})
        self.assertEqual(found.json()["connection"]["connection_id"], vision)
        tried = await self.sam.post("/api/own/connections/try", json={"base_url": LLAMA})
        self.assertEqual((tried.json()["detected"], [m["name"] for m in tried.json()["models"]]), ("openai", [QWEN]))
        checked = await self.sam.post("/api/own/connections/check-all")
        self.assertEqual([(c["name"], c["connect_timeout"], c["models_found"]) for c in checked.json()],
                         [("desk", 7, 1), ("vision", 60, 2)])
        defaults = (await self.sam.get("/api/own/connections/defaults")).json()
        self.assertEqual(defaults, {"connect_timeout": 60, "answer_timeout": 300, "open": True})

    async def test_the_admin_sees_and_removes_a_members_server(self):
        household = await self.added(self.alex, "admin", "router", "http://router.example.lan/v1")
        mine = await self.added(self.sam, "own", "pi", LLAMA)
        listed = (await self.alex.get("/api/admin/member-connections")).json()
        self.assertEqual(listed, [{"connection_id": mine, "owner_username": "sam", "name": "pi", "base_url": LLAMA,
                                   "models": [QWEN]}])
        self.assertRefused(await self.sam.get("/api/admin/member-connections"), 403, "not_admin")
        self.assertRefused(await self.sam.delete(f"/api/admin/member-connections/{mine}"), 403, "not_admin")
        self.assertRefused(await self.alex.delete(f"/api/admin/member-connections/{household}"),
                           404, "no_such_connection")
        response = await self.alex.delete(f"/api/admin/member-connections/{mine}")
        self.assertEqual(response.json(), {"deleted": mine})
        self.assertEqual((await self.sam.get("/api/own/connections")).json(), [])
        self.assertEqual((await self.alex.get("/api/admin/member-connections")).json(), [])

    async def test_a_key_is_in_one_connection_only(self):
        made = await self.alex.post("/api/admin/connections",
                                    json={"name": "pi", "base_url": LLAMA, "api_key": "sk-made-up-one"})
        household = made.json()["connection_id"]
        self.assertRefused(await self.sam.post("/api/own/connections",
                                               json={"name": "pi", "base_url": "http://192.0.2.7:8080/v1",
                                                     "api_key": "  sk-made-up-one "}), 409, "api_key_taken")
        self.assertRefused(await self.alex.post("/api/admin/connections",
                                                json={"name": "again", "base_url": LLAMA,
                                                      "api_key": "sk-made-up-one"}), 409, "api_key_taken")
        mine = (await self.sam.post("/api/own/connections",
                                    json={"name": "pi", "base_url": LLAMA, "api_key": "sk-made-up-two"})).json()
        self.assertRefused(await self.alex.put(f"/api/connections/{household}/key", json={"api_key": "sk-made-up-two"}),
                           409, "api_key_taken")
        self.assertRefused(await self.kim.post("/api/own/connections",
                                               json={"name": "pi", "base_url": LLAMA, "api_key": "sk-made-up-two"}),
                           409, "api_key_taken")
        self.assertEqual((await self.kim.post("/api/own/connections",
                                              json={"name": "open", "base_url": LLAMA})).status_code, 200)
        self.assertEqual((await self.sam.delete(f"/api/connections/{mine['connection_id']}")).status_code, 200)
        self.assertEqual((await self.alex.put(f"/api/connections/{household}/key",
                                              json={"api_key": "sk-made-up-two"})).status_code, 200)
        self.assertEqual((await self.kim.post("/api/own/connections",
                                              json={"name": "pi", "base_url": LLAMA,
                                                    "api_key": "sk-made-up-one"})).status_code, 200)

    async def test_with_adding_closed_a_member_keeps_and_uses_their_servers(self):
        mine = await self.added(self.sam, "own", "pi", LLAMA)
        qwen = await self.model_of(self.sam, mine)
        response = await self.alex.put("/api/admin/settings/allow_own_servers", json={"value": False})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIs((await self.sam.get("/api/own/connections/defaults")).json()["open"], False)
        self.assertRefused(await self.kim.post("/api/own/connections", json={"name": "pi", "base_url": LLAMA}),
                           403, "own_servers_closed")
        self.assertRefused(await self.kim.post("/api/own/connections/try", json={"base_url": LLAMA}),
                           403, "own_servers_closed")
        self.assertRefused(await self.sam.put(f"/api/connections/{mine}",
                                              json={"name": "pi", "base_url": "http://elsewhere.example.lan/v1",
                                                    "connect_timeout": 5, "answer_timeout": 5,
                                                    "requests_at_a_time": None}),
                           403, "own_servers_closed")
        self.assertEqual((await self.sam.post(f"/api/connections/{mine}/check")).status_code, 200)
        self.assertEqual((await self.chat(self.sam, qwen)).status_code, 200)
        await self.alex.put("/api/admin/settings/allow_own_servers", json={"value": True})
        self.assertIs((await self.sam.get("/api/own/connections/defaults")).json()["open"], True)


if __name__ == "__main__":
    unittest.main()
