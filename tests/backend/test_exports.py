"""Tests of exporting and importing conversations, against the database the
configuration in LMCONMAN_CONFIG_DIR names, rebuilt before each test, and the
made-up model servers of fake_servers.py, in the test's own process; no request
leaves it.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_exports.py'
"""

import base64
import json
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from unittest import mock
from urllib.parse import urlsplit

import httpx

import scratch
from fake_servers import FakeServers
from lmconman import config as configuration
from lmconman import passwords, storage
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"
PNG = b"\x89PNG\r\n\x1a\n" + b"made-up image data" * 10
QWEN = "../models/qwen3-4b-Q4_K_M.gguf"


def setUpModule():
    scratch.require()


class ExportTest(unittest.IsolatedAsyncioTestCase):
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
        made = await self.alex.post("/api/admin/connections",
                                    json={"name": "pi", "base_url": "http://llama.example.lan:8080/v1"})
        await self.alex.post(f"/api/connections/{made.json()['connection_id']}/check")
        self.qwen = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}[QWEN]

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        client.account_id = (await client.get("/api/me")).json()["account_id"]
        self.addCleanup(storage.remove_account_folder, self.config, client.account_id)
        return client

    def images_of(self, client: httpx.AsyncClient) -> list[str]:
        folder = storage.account_folder(self.config, client.account_id) / "images"
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    async def chat(self) -> tuple[int, int, int]:
        """A conversation of alex's with qwen: a message with an image, and its
        reply regenerated; the conversation's id, the message's and the first
        reply's."""
        image = (await self.alex.post("/api/files", params={"name": "cat.png"}, content=PNG)).json()["file_id"]
        chat = (await self.alex.post("/api/conversations",
                                     json={"title": "Cat pictures!", "model_id": self.qwen})).json()["conversation_id"]
        await self.alex.post(f"/api/conversations/{chat}/messages", json={"content": "Look", "file_ids": [image]})
        path = (await self.alex.get(f"/api/conversations/{chat}/messages")).json()
        await self.alex.post(f"/api/conversations/{chat}/regenerate", json={"parent_id": path[0]["message_id"]})
        return chat, path[0]["message_id"], path[1]["message_id"]

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_a_conversation_exported_and_imported_comes_back_whole(self):
        chat, _, _ = await self.chat()
        response = await self.alex.get(f"/api/conversations/{chat}/export")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["content-disposition"], 'attachment; filename="cat-pictures.json"')
        exported = response.json()
        self.assertEqual((exported["format"], exported["version"], len(exported["conversations"])),
                         ("lmconman-conversations", 1, 1))
        messages = exported["conversations"][0]["messages"]
        self.assertEqual([(m["role"], m["content"]) for m in messages],
                         [("user", "Look"), ("assistant", "Hello"), ("assistant", "Hello")])
        self.assertEqual([(i["name"], base64.b64decode(i["data"])) for i in messages[0]["images"]], [("cat.png", PNG)])
        self.assertNotIn("path", messages[0]["images"][0])

        imported = await self.sam.post("/api/import", content=response.content)
        self.assertEqual(imported.status_code, 200, imported.text)
        [copy] = imported.json()["conversation_ids"]
        original = (await self.alex.get(f"/api/conversations/{chat}/messages")).json()
        again = (await self.sam.get(f"/api/conversations/{copy}/messages")).json()
        fields = ("role", "content", "model_name", "connection_name", "created_at", "version", "versions")
        self.assertEqual([[m[f] for f in fields] for m in again], [[m[f] for f in fields] for m in original])
        self.assertEqual(again[1]["model_id"], None)
        self.assertEqual([f["name"] for f in again[0]["files"]], ["cat.png"])
        picture = await self.sam.get(f"/api/files/{again[0]['files'][0]['file_id']}")
        self.assertEqual(picture.content, PNG)
        conversation = (await self.sam.get(f"/api/conversations/{copy}")).json()
        self.assertEqual((conversation["title"], conversation["model_id"]), ("Cat pictures!", self.qwen))

    async def test_markdown_holds_the_path_shown(self):
        chat, _, _ = await self.chat()
        response = await self.alex.get(f"/api/conversations/{chat}/export", params={"format": "markdown"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("text/markdown"))
        self.assertEqual(response.headers["content-disposition"], 'attachment; filename="cat-pictures.md"')
        text = response.text
        self.assertTrue(text.startswith("# Cat pictures!\n\n**You**, "), text)
        self.assertIn("Look\n\n*Image: cat.png*", text)
        self.assertEqual(text.count(f"**{QWEN} on pi**"), 1)
        self.assertTrue(text.endswith("Hello\n"), text)

    async def test_one_message_and_everything(self):
        chat, message, reply = await self.chat()
        response = await self.alex.get(f"/api/messages/{reply}/export")
        self.assertEqual(response.headers["content-disposition"],
                         f'attachment; filename="cat-pictures-message-{reply}.json"')
        [conversation] = response.json()["conversations"]
        self.assertEqual([(m["id"], m["parent"]) for m in conversation["messages"]], [(message, None), (reply, message)])
        self.assertEqual(conversation["leaf"], reply)
        other = (await self.alex.post("/api/conversations", json={"title": "", "model_id": None})).json()
        everything = await self.alex.get("/api/export")
        self.assertEqual(everything.headers["content-disposition"],
                         f'attachment; filename="lmconman-conversations-{datetime.now(timezone.utc):%Y-%m-%d}.json"')
        self.assertEqual(len(everything.json()["conversations"]), 2)
        markdown = (await self.alex.get("/api/export", params={"format": "markdown"})).text
        self.assertEqual(markdown.count("\n---\n"), 1)
        self.assertIn("# Untitled", markdown)
        self.assertEqual((await self.sam.get("/api/export")).json()["conversations"], [])
        self.assertTrue(other["conversation_id"])

    async def test_several_messages_and_several_conversations(self):
        chat, message, reply = await self.chat()
        second = (await self.alex.post("/api/conversations", json={"title": "Second", "model_id": self.qwen})).json()
        third = (await self.alex.post("/api/conversations", json={"title": "Third", "model_id": self.qwen})).json()
        address = f"/api/conversations/{chat}/export"
        response = await self.alex.get(address, params={"message": [reply, message]})
        self.assertEqual(response.headers["content-disposition"], 'attachment; filename="cat-pictures-messages.json"')
        [conversation] = response.json()["conversations"]
        self.assertEqual([(m["id"], m["parent"]) for m in conversation["messages"]], [(message, None), (reply, message)])
        self.assertEqual([i["name"] for i in conversation["messages"][0]["images"]], ["cat.png"])
        self.assertEqual((await self.sam.post("/api/import", content=response.content)).status_code, 200)
        text = (await self.alex.get(address, params={"message": [message, reply], "format": "markdown"})).text
        self.assertEqual((text.count("**You**"), text.count(f"**{QWEN} on pi**")), (1, 1))
        self.assertRefused(await self.alex.get(address, params={"message": [reply]}), 400, "messages_invalid")
        self.assertRefused(await self.sam.get(address, params={"message": [message]}), 404, "no_such_conversation")

        wanted = [chat, third["conversation_id"]]
        some = await self.alex.get("/api/export", params={"conversation": wanted})
        self.assertEqual({c["title"] for c in some.json()["conversations"]}, {"Cat pictures!", "Third"})
        self.assertRefused(await self.sam.get("/api/export", params={"conversation": [second["conversation_id"]]}), 404,
                           "no_such_conversation")

    async def test_no_one_exports_another_persons_conversations(self):
        chat, _, reply = await self.chat()
        self.assertRefused(await self.sam.get(f"/api/conversations/{chat}/export"), 404, "no_such_conversation")
        self.assertRefused(await self.sam.get(f"/api/messages/{reply}/export"), 404, "no_such_message")
        self.assertRefused(await self.alex.get(f"/api/conversations/{chat}/export", params={"format": "pdf"}),
                           400, "request_invalid")

    async def test_an_import_not_of_the_format_or_refused_keeps_nothing(self):
        chat, _, _ = await self.chat()
        exported = (await self.alex.get(f"/api/conversations/{chat}/export")).json()
        for body in (b"not json", json.dumps({**exported, "format": "other"}).encode(),
                     json.dumps({**exported, "version": 2}).encode()):
            self.assertRefused(await self.sam.post("/api/import", content=body), 400, "import_invalid")

        def with_image(data: str) -> bytes:
            changed = json.loads(json.dumps(exported))
            changed["conversations"][0]["messages"][0]["images"][0]["data"] = data
            return json.dumps(changed).encode()

        self.assertRefused(await self.sam.post("/api/import", content=with_image("not base64!")), 400, "import_invalid")
        self.assertRefused(await self.sam.post("/api/import", content=with_image(base64.b64encode(b"text").decode())),
                           415, "file_type_invalid")
        broken = json.loads(json.dumps(exported))
        broken["conversations"][0]["messages"] = broken["conversations"][0]["messages"][1:2] + \
            broken["conversations"][0]["messages"][:1]
        broken["conversations"][0]["messages"][0]["parent"] = None
        self.assertRefused(await self.sam.post("/api/import", content=json.dumps(broken).encode()), 400,
                           "parent_invalid")
        self.assertEqual(self.images_of(self.sam), [])
        self.assertEqual((await self.sam.get("/api/conversations")).json(), [])
        self.app.state.config = replace(self.config, storage=replace(self.config.storage, max_upload_mb=1))
        self.assertRefused(await self.sam.post("/api/import", content=b"x" * (1024 * 1024 + 1)), 413, "file_too_large")


if __name__ == "__main__":
    unittest.main()
