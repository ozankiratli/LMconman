"""Tests of the conversations and their replies, against the database the
configuration in LMCONMAN_CONFIG_DIR names, rebuilt before each test, and the
made-up model servers of fake_servers.py, in the test's own process; no request
leaves it. One test serves the application with Uvicorn on 127.0.0.1:8644, the
port of the agent's test servers, for as long as it runs.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_chat.py'
"""

import asyncio
import base64
import json
import unittest
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

import httpx
import uvicorn

import scratch
from lmcm import config as configuration
from lmcm import conversations, passwords, replies, sessions, storage
from lmcm.app import create_app
from lmcm.db import Refused, call, connect
from fake_servers import KEY, FakeServers

STRONG = "Correct-Horse-42-Battery!"
SERVER_PORT = 8644
PNG = b"\x89PNG\r\n\x1a\n" + b"made-up image data" * 10
PNG_URL = "data:image/png;base64," + base64.b64encode(PNG).decode()


def setUpModule():
    scratch.require()


def events_in(text: str) -> list[tuple[str, dict]]:
    """The server-sent events in TEXT, as names and data."""
    found = []
    for block in text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            found.append((lines["event"], json.loads(lines["data"])))
    return found


def events(response: httpx.Response) -> list[tuple[str, dict]]:
    """The server-sent events of RESPONSE, as names and data."""
    return events_in(response.text)


class Page:
    """A page's request to the application of TEST, called as an ASGI app in
    the test's own process with CLIENT's session: the events it is answered
    with, as they arrive, and the page going away. A page not TAKING stops
    taking the answer at the first piece of a reply, and STUCK is set."""

    def __init__(self, test: "ChatTest", client: httpx.AsyncClient, method: str, path: str,
                 body: dict | None = None, taking: bool = True):
        public = urlsplit(test.config.server.public_url)
        cookie = test.config.auth.cookie_name
        self.body = b"" if body is None else json.dumps(body).encode()
        headers = [(b"host", public.netloc.encode()), (b"origin", test.origin.encode()),
                   (b"cookie", f"{cookie}={client.cookies[cookie]}".encode())]
        if body is not None:
            headers += [(b"content-type", b"application/json"), (b"content-length", str(len(self.body)).encode())]
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
                 "scheme": public.scheme, "path": path, "raw_path": path.encode(), "query_string": b"",
                 "root_path": "", "client": ("127.0.0.1", 50000), "server": (public.hostname, public.port),
                 "headers": headers}
        self.taking = taking
        self.requested = False
        self.gone = asyncio.Event()
        self.stuck = asyncio.Event()
        self.status: int | None = None
        self.headers: dict[str, str] = {}
        self.chunks: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.text = ""
        self.ended = False
        self.task = asyncio.create_task(test.app(scope, self.receive, self.send))
        test.addAsyncCleanup(self.leave)

    async def receive(self) -> dict:
        if not self.requested:
            self.requested = True
            return {"type": "http.request", "body": self.body, "more_body": False}
        await self.gone.wait()
        return {"type": "http.disconnect"}

    async def send(self, message: dict) -> None:
        if message["type"] == "http.response.start":
            self.status = message["status"]
            self.headers = {name.decode().lower(): value.decode() for name, value in message["headers"]}
        elif message["type"] == "http.response.body":
            body = message.get("body", b"")
            if not self.taking and b"event: delta" in body:
                self.stuck.set()
                await self.gone.wait()
            self.chunks.put_nowait(body)
            if not message.get("more_body", False):
                self.chunks.put_nowait(None)

    async def event(self) -> tuple[str, dict] | None:
        """The next event, or None when the answer has ended."""
        async with asyncio.timeout(5):
            while "\n\n" not in self.text:
                if self.ended:
                    return None
                chunk = await self.chunks.get()
                if chunk is None:
                    self.ended = True
                else:
                    self.text += chunk.decode()
        block, self.text = self.text.split("\n\n", 1)
        return events_in(block + "\n\n")[0]

    async def next(self, name: str) -> dict:
        """The data of the next event named NAME, passing the others."""
        while (found := await self.event()) is not None:
            if found[0] == name:
                return found[1]
        raise AssertionError(f"the answer ended without an event named {name}")

    async def rest(self) -> list[tuple[str, dict]]:
        """The events left, until the answer ends."""
        found = []
        while (one := await self.event()) is not None:
            found.append(one)
        return found

    async def leave(self) -> None:
        """Goes away, and waits until the application has ended the request."""
        self.gone.set()
        async with asyncio.timeout(5):
            await self.task


class ChatTest(unittest.IsolatedAsyncioTestCase):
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
        self.connections = {}
        for name, base_url in (("pi", "http://llama.example.lan:8080/v1"), ("box", "http://ollama.example.lan:11434"),
                               ("crash", "http://crash.example.lan/v1"), ("slow", "http://trickle.example.lan/v1")):
            response = await self.alex.post("/api/admin/connections", json={"name": name, "base_url": base_url})
            self.connections[name] = response.json()["connection_id"]
        await self.alex.post("/api/admin/connections/check-all")
        self.models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}
        self.qwen = self.models["../models/qwen3-4b-Q4_K_M.gguf"]

    def browser(self) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        return client

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        client = self.browser()
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        account_id = (await client.get("/api/me")).json()["account_id"]
        self.addCleanup(storage.remove_account_folder, self.config, account_id)
        client.account_id = account_id
        return client

    async def image(self, client: httpx.AsyncClient | None = None, content: bytes = PNG) -> int:
        """The id of an image uploaded into the files of CLIENT, alex by default."""
        response = await (client or self.alex).post("/api/files", params={"name": "cat.png"}, content=content)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["file_id"]

    async def conversation(self, model_id: int | None, title: str = "") -> int:
        response = await self.alex.post("/api/conversations", json={"title": title, "model_id": model_id})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["conversation_id"]

    async def send(self, conversation_id: int, content: str, parent_id: int | None = None) -> list:
        response = await self.alex.post(f"/api/conversations/{conversation_id}/messages",
                                        json={"content": content, "parent_id": parent_id})
        self.assertEqual(response.status_code, 200, response.text)
        return events(response)

    async def path(self, conversation_id: int) -> list[dict]:
        return (await self.alex.get(f"/api/conversations/{conversation_id}/messages")).json()

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_a_conversation_and_its_settings(self):
        chat = await self.conversation(self.qwen, "Trip")
        self.assertEqual([c["conversation_id"] for c in (await self.alex.get("/api/conversations")).json()], [chat])
        renamed = await self.alex.put(f"/api/conversations/{chat}/title", json={"title": "Trip to Lisbon"})
        self.assertEqual(renamed.json()["title"], "Trip to Lisbon")
        settings = await self.alex.put(f"/api/conversations/{chat}/settings",
                                       json={"system_prompt": "Answer briefly.", "output_limit": 256})
        self.assertEqual((settings.json()["system_prompt"], settings.json()["output_limit"]),
                         ("Answer briefly.", 256))
        switched = await self.alex.put(f"/api/conversations/{chat}/model", json={"model_id": self.models["gemma4"]})
        self.assertEqual((switched.json()["model_name"], switched.json()["connection_name"]), ("gemma4", "box"))
        self.assertRefused(await self.sam.get(f"/api/conversations/{chat}"), 404, "no_such_conversation")
        self.assertEqual((await self.alex.delete(f"/api/conversations/{chat}")).json(), {"deleted": chat})
        self.assertEqual((await self.alex.get("/api/conversations")).json(), [])

    async def test_searching_every_conversation(self):
        chat = await self.conversation(self.qwen, "Weevils")
        long = "filler " * 100 + "Zyzzyva" + " filler" * 200
        await self.send(chat, long)
        await self.send(chat, "Edited since")
        titled = await self.conversation(self.qwen, "On the zyzzyva")
        found = (await self.alex.post("/api/search", json={"query": " ZYZZYVA "})).json()
        self.assertEqual(([c["conversation_id"] for c in found["chats"]], found["more"]), ([titled, chat], False))
        self.assertEqual((found["chats"][0]["messages"], found["chats"][1]["total"]), ([], 1))
        [message] = found["chats"][1]["messages"]
        self.assertEqual((message["role"], message["other"]), ("user", True))
        self.assertIn("Zyzzyva", message["content"])
        self.assertTrue(message["content"].startswith("...") and len(message["content"]) < 900, message)
        self.assertEqual((await self.sam.post("/api/search", json={"query": "zyzzyva"})).json(), {"chats": [], "more": False})
        with mock.patch("lmcm.conversations.SEARCH_CHATS", 1):
            capped = (await self.alex.post("/api/search", json={"query": "zyzzyva"})).json()
        self.assertEqual((len(capped["chats"]), capped["more"]), (1, True))
        self.assertRefused(await self.alex.post("/api/search", json={"query": "x" * 201}), 400, "request_invalid")

    async def test_deleting_a_conversation_offers_the_files_no_other_uses(self):
        def on_disk() -> int:
            return len(list((storage.account_folder(self.config, self.alex.account_id) / "images").iterdir()))

        only, shared = await self.image(), await self.image()
        chat, other = await self.conversation(self.qwen), await self.conversation(self.qwen)
        await self.send_with(chat, "Look", [only, shared])
        await self.send_with(other, "Again", [shared])
        offered = await self.alex.get(f"/api/conversations/{chat}/files")
        self.assertEqual([(f["file_id"], f["kind"], f["name"], f["size"]) for f in offered.json()],
                         [(only, "image", "cat.png", len(PNG))])
        self.assertRefused(await self.sam.get(f"/api/conversations/{chat}/files"), 404, "no_such_conversation")
        self.assertRefused(await self.sam.delete(f"/api/conversations/{chat}?with_files=true"), 404,
                           "no_such_conversation")
        self.assertEqual(on_disk(), 2)
        deleted = await self.alex.delete(f"/api/conversations/{chat}?with_files=true")
        self.assertEqual(deleted.json(), {"deleted": chat, "files": 1, "removed": True})
        self.assertEqual([f["file_id"] for f in (await self.alex.get("/api/files")).json()], [shared])
        self.assertEqual(on_disk(), 1)
        self.assertEqual((await self.alex.delete(f"/api/conversations/{other}")).json(), {"deleted": other})
        self.assertEqual(([f["file_id"] for f in (await self.alex.get("/api/files")).json()], on_disk()), ([shared], 1))

    async def test_sending_a_message_streams_the_reply_and_stores_it(self):
        chat = await self.conversation(self.qwen)
        streamed = await self.send(chat, "Plan a trip\nto Lisbon, please")
        names = [name for name, _ in streamed]
        self.assertEqual(names, ["user", "delta", "delta", "done"])
        self.assertEqual("".join(data["content"] for name, data in streamed if name == "delta"), "Hello")
        done = streamed[-1][1]
        self.assertEqual((done["state"], done["prompt_tokens"], done["completion_tokens"]), ("complete", 12, 2))
        user, answer = await self.path(chat)
        self.assertEqual((user["message_id"], user["content"]), (streamed[0][1]["message_id"], "Plan a trip\nto Lisbon, please"))
        self.assertEqual((answer["message_id"], answer["content"], answer["model_name"], answer["connection_name"]),
                         (done["message_id"], "Hello", "../models/qwen3-4b-Q4_K_M.gguf", "pi"))
        self.assertEqual((await self.alex.get(f"/api/conversations/{chat}")).json()["title"], "Plan a trip")
        sent = self.fakes.bodies("/v1/chat/completions")[0]
        self.assertEqual(sent, {"model": "../models/qwen3-4b-Q4_K_M.gguf", "stream": True,
                                "stream_options": {"include_usage": True},
                                "messages": [{"role": "user", "content": "Plan a trip\nto Lisbon, please"}]})

    async def test_the_system_prompt_the_history_and_the_output_limit_are_sent(self):
        chat = await self.conversation(self.qwen, "Kept")
        await self.alex.put(f"/api/conversations/{chat}/settings",
                            json={"system_prompt": "Answer briefly.", "output_limit": 256})
        first = await self.send(chat, "One")
        await self.send(chat, "Two", parent_id=first[-1][1]["message_id"])
        sent = self.fakes.bodies("/v1/chat/completions")[1]
        self.assertEqual(sent["messages"], [{"role": "system", "content": "Answer briefly."},
                                            {"role": "user", "content": "One"},
                                            {"role": "assistant", "content": "Hello"},
                                            {"role": "user", "content": "Two"}])
        self.assertEqual(sent["max_completion_tokens"], 256)
        self.assertEqual((await self.alex.get(f"/api/conversations/{chat}")).json()["title"], "Kept")

    async def test_ollamas_reasoning_and_the_window_the_admin_sets(self):
        chat = await self.conversation(self.models["gemma4"])
        streamed = await self.send(chat, "Hello")
        self.assertEqual(streamed[1], ("delta", {"content": "", "reasoning": "Thinking."}))
        answer = (await self.path(chat))[-1]
        self.assertEqual((answer["content"], answer["reasoning"], answer["prompt_tokens"], answer["completion_tokens"]),
                         ("Hi there", "Thinking.", 20, 3))
        self.assertNotIn("options", self.fakes.bodies("/api/chat")[0])
        await self.alex.put(f"/api/models/{self.models['gemma4']}", json={"context": 8192})
        await self.alex.put(f"/api/conversations/{chat}/settings", json={"system_prompt": "", "output_limit": 100})
        await self.send(chat, "Again", parent_id=answer["message_id"])
        self.assertEqual(self.fakes.bodies("/api/chat")[1]["options"], {"num_ctx": 8192, "num_predict": 100})

    async def test_a_server_error_is_a_failed_reply_left_out_of_what_follows(self):
        chat = await self.conversation(self.models["broken-model"])
        streamed = await self.send(chat, "Hello")
        self.assertEqual(streamed[-1][0], "failed")
        self.assertEqual(streamed[-1][1]["error"], "http_500: model crashed")
        failed = (await self.path(chat))[-1]
        self.assertEqual((failed["state"], failed["error"], failed["content"]), ("failed", "http_500: model crashed", ""))
        await self.alex.put(f"/api/conversations/{chat}/model", json={"model_id": self.qwen})
        await self.send(chat, "Try again", parent_id=failed["message_id"])
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [{"role": "user", "content": "Hello"}, {"role": "user", "content": "Try again"}])

    async def test_an_error_partway_keeps_what_arrived(self):
        chat = await self.conversation(self.models["old-model"])
        streamed = await self.send(chat, "Hello")
        self.assertEqual([name for name, _ in streamed], ["user", "delta", "failed"])
        failed = (await self.path(chat))[-1]
        self.assertEqual((failed["state"], failed["content"], failed["error"]),
                         ("failed", "Par", "server_error: an error was encountered while running the model"))

    async def test_a_server_that_does_not_answer(self):
        chat = await self.conversation(self.qwen)
        await self.alex.put(f"/api/connections/{self.connections['pi']}",
                            json={"name": "pi", "base_url": "http://down.example.lan:8080/v1",
                                  "connect_timeout": 60, "answer_timeout": 300, "requests_at_a_time": None})
        streamed = await self.send(chat, "Hello")
        self.assertEqual(streamed[-1][1]["error"], "unreachable")

    async def test_regenerating_keeps_the_earlier_reply(self):
        chat = await self.conversation(self.qwen)
        first = await self.send(chat, "Hello")
        user_id, reply_id = first[0][1]["message_id"], first[-1][1]["message_id"]
        response = await self.alex.post(f"/api/conversations/{chat}/regenerate", json={"parent_id": user_id})
        again = events(response)
        self.assertEqual([name for name, _ in again], ["delta", "delta", "done"])
        path = await self.path(chat)
        self.assertEqual([m["message_id"] for m in path], [user_id, again[-1][1]["message_id"]])
        self.assertEqual((path[-1]["version"], path[-1]["versions"]), (2, 2))
        self.assertEqual([m["version_ids"] for m in path], [[user_id], [reply_id, again[-1][1]["message_id"]]])
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [{"role": "user", "content": "Hello"}])
        self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/regenerate", json={"parent_id": reply_id}),
                           400, "parent_invalid")
        chosen = await self.alex.post(f"/api/messages/{reply_id}/choose")
        self.assertEqual(chosen.json(), {"leaf_id": reply_id})
        self.assertEqual([m["message_id"] for m in await self.path(chat)], [user_id, reply_id])

    async def test_editing_a_message_sends_another_in_its_place(self):
        chat = await self.conversation(self.qwen)
        first = await self.send(chat, "One")
        second = await self.send(chat, "Two", parent_id=first[-1][1]["message_id"])
        edited = await self.send(chat, "Two, edited", parent_id=first[-1][1]["message_id"])
        path = await self.path(chat)
        self.assertEqual([m["content"] for m in path], ["One", "Hello", "Two, edited", "Hello"])
        self.assertEqual((path[2]["version"], path[2]["versions"]), (2, 2))
        self.assertNotEqual(edited[0][1]["message_id"], second[0][1]["message_id"])
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"][-1],
                         {"role": "user", "content": "Two, edited"})

    async def test_nothing_is_added_without_a_usable_model(self):
        chat = await self.conversation(None)
        self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/messages", json={"content": "Hi"}),
                           400, "no_model")
        gone = await self.conversation(self.models["gemma4"])
        await self.alex.put(f"/api/connections/{self.connections['box']}",
                            json={"name": "box", "base_url": "http://openai.example.lan/v1",
                                  "connect_timeout": 60, "answer_timeout": 300, "requests_at_a_time": None})
        checked = await self.alex.post(f"/api/connections/{self.connections['box']}/check")
        self.assertIsNone(checked.json()["connection"]["check_error"])
        self.assertRefused(await self.alex.post(f"/api/conversations/{gone}/messages", json={"content": "Hi"}),
                           400, "model_unavailable")
        self.assertEqual((await self.path(chat), await self.path(gone)), ([], []))

    async def test_another_person_cannot_send_to_a_conversation(self):
        chat = await self.conversation(self.qwen)
        self.assertRefused(await self.sam.post(f"/api/conversations/{chat}/messages", json={"content": "Hi"}),
                           404, "no_such_conversation")
        self.assertRefused(await self.sam.post(f"/api/conversations/{chat}/regenerate", json={"parent_id": 1}),
                           404, "no_such_conversation")

    async def test_an_openai_compatible_servers_reasoning(self):
        think = await self.alex.post("/api/admin/connections",
                                     json={"name": "think", "base_url": "http://thinker.example.lan/v1"})
        await self.alex.post(f"/api/connections/{think.json()['connection_id']}/check")
        models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}
        chat = await self.conversation(models["thinking-model"])
        streamed = await self.send(chat, "Hello")
        self.assertEqual([data for name, data in streamed if name == "delta"],
                         [{"content": "", "reasoning": "Plan"}, {"content": "", "reasoning": " it."},
                          {"content": "Done", "reasoning": ""}])
        answer = (await self.path(chat))[-1]
        self.assertEqual((answer["content"], answer["reasoning"]), ("Done", "Plan it."))

    # The context meter ------------------------------------------------------------

    async def count(self, conversation_id: int, content: str, parent_id: int | None = None,
                    file_ids: list[int] | None = None) -> dict:
        response = await self.alex.post(f"/api/conversations/{conversation_id}/count",
                                        json={"content": content, "parent_id": parent_id, "file_ids": file_ids or []})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_the_meter_counts_exactly_where_the_server_counts(self):
        await self.alex.put(f"/api/connections/{self.connections['pi']}/key", json={"api_key": KEY})
        chat = await self.conversation(self.qwen)
        await self.alex.put(f"/api/conversations/{chat}/settings",
                            json={"system_prompt": "Answer briefly.", "output_limit": 256})
        reply_id = (await self.send(chat, "One"))[-1][1]["message_id"]
        self.assertEqual(await self.count(chat, "Two", reply_id),
                         {"tokens": 140, "exact": True, "window": 8192, "window_assumed": False,
                          "images_left_out": 0})
        self.assertEqual(self.fakes.requests[-1].headers["authorization"], f"Bearer {KEY}")
        await self.send(chat, "Two", parent_id=reply_id)
        self.assertEqual(self.fakes.bodies("/v1/chat/completions/input_tokens")[-1],
                         self.fakes.bodies("/v1/chat/completions")[-1])

    async def test_the_meter_counts_what_the_draft_would_follow(self):
        chat = await self.conversation(self.qwen)
        first = await self.send(chat, "One")
        user_id, reply_id = first[0][1]["message_id"], first[-1][1]["message_id"]
        self.assertEqual((await self.count(chat, "", reply_id))["tokens"], 120)
        self.assertEqual((await self.count(chat, "Other", None))["tokens"], 110)
        self.assertEqual(self.fakes.bodies("/v1/chat/completions/input_tokens")[-1]["messages"],
                         [{"role": "user", "content": "Other"}])
        self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/count",
                                                json={"content": "Two", "parent_id": user_id}), 400, "parent_invalid")
        self.assertRefused(await self.sam.post(f"/api/conversations/{chat}/count", json={"content": "Hi"}),
                           404, "no_such_conversation")
        self.assertRefused(await self.alex.post(f"/api/conversations/{await self.conversation(None)}/count",
                                                json={"content": "Hi"}), 400, "no_model")
        asked = len(self.fakes.requests)
        empty = await self.count(await self.conversation(self.qwen), "")
        self.assertEqual((empty["tokens"], empty["exact"]), (0, True))
        self.assertEqual(len(self.fakes.requests), asked)

    async def test_the_meter_estimates_elsewhere(self):
        chat = await self.conversation(self.models["gemma4"])
        draft = chr(0xE7) * 3 + "abcdefg"
        self.assertEqual((len(draft), len(draft.encode())), (10, 13))
        self.assertEqual(await self.count(chat, draft),
                         {"tokens": 4, "exact": False, "window": 4096, "window_assumed": True, "images_left_out": 0})
        await self.alex.put(f"/api/models/{self.models['gemma4']}", json={"context": 8192})
        self.assertEqual(await self.count(chat, draft),
                         {"tokens": 4, "exact": False, "window": 8192, "window_assumed": False, "images_left_out": 0})
        plain = await self.conversation(self.models["broken-model"])
        asked = self.fakes.paths("crash")
        self.assertEqual(await self.count(plain, "Hello"),
                         {"tokens": 2, "exact": False, "window": None, "window_assumed": False, "images_left_out": 0})
        self.assertEqual(self.fakes.paths("crash"), asked)

    async def test_the_meter_estimates_when_the_server_gives_no_count(self):
        chat = await self.conversation(self.qwen)
        await self.alex.put(f"/api/connections/{self.connections['pi']}",
                            json={"name": "pi", "base_url": "http://down.example.lan:8080/v1",
                                  "connect_timeout": 60, "answer_timeout": 300, "requests_at_a_time": None})
        self.assertEqual(await self.count(chat, "Hello"),
                         {"tokens": 2, "exact": False, "window": 8192, "window_assumed": False, "images_left_out": 0})
        self.assertEqual(self.fakes.paths("down"), ["/v1/chat/completions/input_tokens"])

    # Images in messages ------------------------------------------------------------

    async def send_with(self, conversation_id: int, content: str, file_ids: list[int],
                        parent_id: int | None = None) -> httpx.Response:
        return await self.alex.post(f"/api/conversations/{conversation_id}/messages",
                                    json={"content": content, "parent_id": parent_id, "file_ids": file_ids})

    async def test_an_image_goes_to_an_openai_compatible_server_as_parts(self):
        chat = await self.conversation(self.qwen)
        file_id = await self.image()
        sent = await self.send_with(chat, "What is this?", [file_id])
        self.assertEqual(events(sent)[-1][0], "done", sent.text)
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": PNG_URL}},
                                                       {"type": "text", "text": "What is this?"}]}])
        user = (await self.path(chat))[0]
        self.assertEqual(user["files"], [{"file_id": file_id, "kind": "image", "name": "cat.png",
                                          "mime_type": "image/png"}])
        listed = {f["file_id"]: f["messages"] for f in (await self.alex.get("/api/files")).json()}
        self.assertEqual(listed[file_id], 1)

    async def test_every_image_on_the_path_is_sent_again(self):
        chat = await self.conversation(self.qwen)
        first = events(await self.send_with(chat, "What is this?", [await self.image()]))
        reply_id = first[-1][1]["message_id"]
        await self.send(chat, "And now?", parent_id=reply_id)
        image_message = {"role": "user", "content": [{"type": "image_url", "image_url": {"url": PNG_URL}},
                                                     {"type": "text", "text": "What is this?"}]}
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [image_message, {"role": "assistant", "content": "Hello"},
                          {"role": "user", "content": "And now?"}])
        regenerated = await self.alex.post(f"/api/conversations/{chat}/regenerate",
                                           json={"parent_id": first[0][1]["message_id"]})
        self.assertEqual(events(regenerated)[-1][0], "done")
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"], [image_message])
        alone = await self.conversation(self.qwen)
        await self.send_with(alone, "", [await self.image()])
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": PNG_URL}}]}])

    async def test_ollama_gets_its_images_as_base64_beside_the_text(self):
        chat = await self.conversation(self.models["gemma4"])
        await self.send_with(chat, "Describe it", [await self.image()])
        self.assertEqual(self.fakes.bodies("/api/chat")[-1]["messages"],
                         [{"role": "user", "content": "Describe it", "images": [base64.b64encode(PNG).decode()]}])

    async def test_a_model_known_not_to_read_images(self):
        chat = await self.conversation(self.qwen)
        first = events(await self.send_with(chat, "What is this?", [await self.image()]))
        await self.alex.put(f"/api/models/{self.qwen}", json={"images": False})
        self.assertRefused(await self.send_with(chat, "Another", [await self.image()],
                                                first[-1][1]["message_id"]), 400, "model_reads_no_images")
        self.assertEqual(len(await self.path(chat)), 2)
        await self.send(chat, "Without one", parent_id=first[-1][1]["message_id"])
        self.assertEqual(self.fakes.bodies("/v1/chat/completions")[-1]["messages"],
                         [{"role": "user", "content": "What is this?"}, {"role": "assistant", "content": "Hello"},
                          {"role": "user", "content": "Without one"}])

    async def test_only_ones_own_images_may_be_attached(self):
        chat = await self.conversation(self.qwen)
        self.assertRefused(await self.send_with(chat, "Hi", [await self.image(self.sam)]), 404, "no_such_file")
        token_hash = sessions.token_hash(self.alex.cookies[self.config.auth.cookie_name])
        async with connect(self.config.db) as conn:
            note = (await call(conn, "add_file", token_hash, "transcript", "transcripts/a.txt", "a.txt", 3,
                               "text/plain"))[0]["add_file"]
        self.assertRefused(await self.send_with(chat, "Hi", [note]), 400, "file_not_an_image")
        self.assertEqual(await self.path(chat), [])

    async def test_an_image_gone_from_disk_refuses_before_anything_is_added(self):
        chat = await self.conversation(self.qwen)
        file_id = await self.image()
        folder = storage.account_folder(self.config, self.alex.account_id) / "images"
        for stored in folder.iterdir():
            stored.unlink()
        self.assertRefused(await self.send_with(chat, "What is this?", [file_id]), 404, "file_missing")
        self.assertEqual(await self.path(chat), [])

    async def test_the_meter_leaves_images_out_and_says_how_many(self):
        chat = await self.conversation(self.qwen)
        first = events(await self.send_with(chat, "What is this?", [await self.image()]))
        counted = await self.count(chat, "And this?", first[-1][1]["message_id"], [await self.image()])
        self.assertEqual((counted["tokens"], counted["exact"], counted["images_left_out"]), (130, True, 2))
        self.assertEqual(self.fakes.bodies("/v1/chat/completions/input_tokens")[-1]["messages"],
                         [{"role": "user", "content": "What is this?"}, {"role": "assistant", "content": "Hello"},
                          {"role": "user", "content": "And this?"}])


class ReplyTest(ChatTest):
    """Replies written apart from any page: the pages that follow one and go
    away, and stopping one."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.addAsyncCleanup(self.app.state.replies.stop_all)

    def page(self, method: str, path: str, body: dict | None = None, taking: bool = True) -> Page:
        """Alex's page, asking for METHOD PATH with BODY."""
        return Page(self, self.alex, method, path, body, taking)

    async def sending(self, content: str = "Hello") -> tuple[int, Page, int]:
        """A conversation with the slow model, a page that sent CONTENT to it
        and has read its reply's first piece, and the id of the person's
        message."""
        chat = await self.conversation(self.models["slow-model"])
        page = self.page("POST", f"/api/conversations/{chat}/messages", {"content": content})
        user = await page.next("user")
        self.assertEqual((await page.next("delta"))["content"], "Half")
        return chat, page, user["message_id"]

    async def written(self, chat: int) -> None:
        """Waits until CHAT's reply is no longer being written."""
        async with asyncio.timeout(5):
            while self.app.state.replies.running(chat) is not None:
                await asyncio.sleep(0.01)

    async def test_every_stream_asks_not_to_be_cached_or_buffered(self):
        chat, first, user_id = await self.sending()
        follower = self.page("GET", f"/api/conversations/{chat}/reply")
        await follower.next("delta")
        self.fakes.gate.set()
        await self.written(chat)
        again = self.page("POST", f"/api/conversations/{chat}/regenerate", {"parent_id": user_id})
        await again.next("delta")
        for name, page in (("sent", first), ("followed", follower), ("regenerated", again)):
            self.assertEqual((page.headers.get("cache-control"), page.headers.get("x-accel-buffering")),
                             ("no-cache", "no"), name)

    async def test_a_reply_goes_on_when_its_page_goes_away(self):
        chat, page, user_id = await self.sending()
        await page.leave()
        shown = (await self.alex.get(f"/api/conversations/{chat}")).json()
        self.assertEqual((shown["replying"], shown["replying_to"]), (True, user_id))
        self.assertEqual([c["replying"] for c in (await self.alex.get("/api/conversations")).json()], [True])
        self.fakes.gate.set()
        await self.written(chat)
        last = (await self.path(chat))[-1]
        self.assertEqual((last["role"], last["state"], last["content"]), ("assistant", "complete", "Half"))
        shown = (await self.alex.get(f"/api/conversations/{chat}")).json()
        self.assertEqual((shown["replying"], shown["replying_to"]), (False, None))

    async def test_a_reply_is_stored_after_the_session_that_sent_it_has_ended(self):
        chat, page, user_id = await self.sending()
        await page.leave()
        self.assertEqual((await self.alex.post("/api/auth/sign-out")).status_code, 200)
        self.fakes.gate.set()
        await self.written(chat)
        again = self.browser()
        response = await again.post("/api/auth/sign-in", json={"username": "alex", "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        path = (await again.get(f"/api/conversations/{chat}/messages")).json()
        self.assertEqual([(m["role"], m["state"], m["content"]) for m in path],
                         [("user", "complete", "Hello"), ("assistant", "complete", "Half")])

    async def test_a_reply_whose_model_is_removed_while_it_is_written_keeps_its_names(self):
        chat, page, _ = await self.sending()
        self.assertEqual((await self.alex.delete(f"/api/models/{self.models['slow-model']}")).status_code, 200)
        self.fakes.gate.set()
        await self.written(chat)
        last = (await self.path(chat))[-1]
        self.assertEqual((last["model_id"], last["model_name"], last["connection_name"], last["content"]),
                         (None, "slow-model", "slow", "Half"))

    async def test_a_page_that_takes_nothing_does_not_hold_the_reply(self):
        response = await self.alex.post("/api/admin/connections",
                                        json={"name": "halting", "base_url": "http://halting.example.lan/v1"})
        await self.alex.post(f"/api/connections/{response.json()['connection_id']}/check")
        models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}
        chat = await self.conversation(models["halting-model"])
        page = self.page("POST", f"/api/conversations/{chat}/messages", {"content": "Hello"}, taking=False)
        async with asyncio.timeout(5):
            await page.stuck.wait()
        self.fakes.gate.set()
        await self.written(chat)
        last = (await self.path(chat))[-1]
        self.assertEqual((last["state"], last["content"]), ("complete", "One two three"))

    async def test_another_page_follows_the_reply_from_its_first_event(self):
        chat, page, user_id = await self.sending()
        joined = self.page("GET", f"/api/conversations/{chat}/reply")
        self.assertEqual(await joined.next("user"), {"message_id": user_id})
        self.assertEqual((await joined.next("delta"))["content"], "Half")
        self.assertEqual(joined.status, 200)
        self.fakes.gate.set()
        done = await page.next("done")
        self.assertEqual((await joined.next("done"), done["state"]), (done, "complete"))
        self.assertEqual((await page.rest(), await joined.rest()), ([], []))
        self.assertRefused(await self.alex.get(f"/api/conversations/{chat}/reply"), 404, "no_such_reply")

    async def test_stop_stores_the_reply_as_stopped_and_ends_its_streams(self):
        chat, page, _ = await self.sending()
        joined = self.page("GET", f"/api/conversations/{chat}/reply")
        await joined.next("delta")
        self.assertEqual((await self.alex.post(f"/api/conversations/{chat}/stop")).json(), {"stopped": chat})
        last = (await self.path(chat))[-1]
        self.assertEqual((last["role"], last["state"], last["content"]), ("assistant", "stopped", "Half"))
        self.assertEqual((await page.rest(), await joined.rest()),
                         ([("done", {"state": "stopped"})], [("done", {"state": "stopped"})]))
        self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/stop"), 404, "no_such_reply")

    async def test_a_conversation_has_one_reply_being_written_at_a_time(self):
        chat, page, user_id = await self.sending()
        before = await self.path(chat)
        async with asyncio.timeout(5):
            self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/messages", json={"content": "Again"}),
                               409, "reply_running")
            self.assertRefused(await self.alex.post(f"/api/conversations/{chat}/regenerate",
                                                    json={"parent_id": user_id}), 409, "reply_running")
        self.assertEqual(await self.path(chat), before)
        other = await self.conversation(self.qwen)
        self.assertEqual((await self.send(other, "Meanwhile"))[-1][0], "done")
        self.assertIsNotNone(self.app.state.replies.running(chat))

    async def test_only_the_conversations_owner_follows_or_stops_its_reply(self):
        chat, page, _ = await self.sending()
        following = Page(self, self.sam, "GET", f"/api/conversations/{chat}/reply")
        self.assertEqual(await following.rest(), [])
        self.assertEqual((following.status, json.loads(following.text)), (404, {"error": "no_such_conversation"}))
        self.assertRefused(await self.sam.post(f"/api/conversations/{chat}/stop"), 404, "no_such_conversation")
        self.assertIsNotNone(self.app.state.replies.running(chat))
        self.assertEqual([c["replying"] for c in (await self.sam.get("/api/conversations")).json()], [])

    async def test_deleting_a_conversation_stops_its_reply_first(self):
        chat, page, _ = await self.sending()
        self.assertEqual((await self.alex.delete(f"/api/conversations/{chat}")).json(), {"deleted": chat})
        self.assertIsNone(self.app.state.replies.running(chat))
        self.assertEqual(await page.rest(), [("done", {"state": "stopped"})])

    async def test_the_application_forgets_replies_left_when_it_starts_and_stores_its_own_when_it_stops(self):
        left = await self.conversation(self.qwen)
        token_hash = sessions.token_hash(self.alex.cookies[self.config.auth.cookie_name])
        async with connect(self.config.db) as conn:
            user_id = (await call(conn, "add_user_message", token_hash, left, None, "Hello", None))[0]["add_user_message"]
            leftover = (await call(conn, "start_reply", token_hash, left, user_id, self.qwen))[0]["start_reply"]
        said = asyncio.Queue()
        told = asyncio.Queue()
        lifespan = asyncio.create_task(self.app({"type": "lifespan", "asgi": {"version": "3.0"}}, said.get, told.put))
        said.put_nowait({"type": "lifespan.startup"})
        async with asyncio.timeout(5):
            self.assertEqual((await told.get())["type"], "lifespan.startup.complete")
        async with connect(self.config.db) as conn:
            with self.assertRaises(Refused) as refused:
                await call(conn, "finish_reply", token_hash, leftover, "x", None, "complete", None, None, None)
        self.assertEqual(refused.exception.key, "no_such_reply")
        chat, page, _ = await self.sending()
        await page.leave()
        said.put_nowait({"type": "lifespan.shutdown"})
        async with asyncio.timeout(5):
            self.assertEqual((await told.get())["type"], "lifespan.shutdown.complete")
            await lifespan
        last = (await self.path(chat))[-1]
        self.assertEqual((last["state"], last["content"]), ("stopped", "Half"))

    async def started(self):
        """A conversation with the slow model, a person's message in it, and
        the reply's events as a generator, as the endpoint streams them."""
        chat = await self.conversation(self.models["slow-model"])
        token_hash = sessions.token_hash(self.alex.cookies[self.config.auth.cookie_name])
        async with connect(self.config.db) as conn:
            user_id = (await call(conn, "add_user_message", token_hash, chat, None, "Hello", None))[0]["add_user_message"]
            pending_id = (await call(conn, "start_reply", token_hash, chat, user_id,
                                     self.models["slow-model"]))[0]["start_reply"]
            access = (await call(conn, "model_access", token_hash, self.models["slow-model"]))[0]
        request = SimpleNamespace(app=self.app)
        replies = conversations.reply(request, token_hash, pending_id, access, [{"role": "user", "content": "Hello"}],
                                      None, None)
        return chat, replies

    async def test_a_reply_stopped_while_streaming_is_kept_as_stopped(self):
        chat, replies = await self.started()
        first = asyncio.Event()

        async def listen():
            async for item in replies:
                if item.startswith("event: delta"):
                    first.set()

        listener = asyncio.create_task(listen())
        await asyncio.wait_for(first.wait(), 5)
        listener.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await listener
        stopped = (await self.path(chat))[-1]
        self.assertEqual((stopped["role"], stopped["state"], stopped["content"]), ("assistant", "stopped", "Half"))

    async def test_a_reply_closed_after_its_first_piece_is_kept_as_stopped(self):
        chat, replies = await self.started()
        async for item in replies:
            if item.startswith("event: delta"):
                break
        await replies.aclose()
        stopped = (await self.path(chat))[-1]
        self.assertEqual((stopped["state"], stopped["content"]), ("stopped", "Half"))

    async def test_a_browser_going_away_under_uvicorn_leaves_the_reply_going(self):
        """The application served by Uvicorn on 127.0.0.1:8644, in this
        process: a browser reads the reply's first piece over a real
        connection and closes it; once the page's following has ended, the
        reply is still being written, and is stored whole when it ends."""
        chat = await self.conversation(self.models["slow-model"])
        closed = asyncio.Event()
        follow = replies.Running.follow

        async def followed(running):
            try:
                async for event in follow(running):
                    yield event
            finally:
                closed.set()

        patcher = mock.patch.object(replies.Running, "follow", followed)
        patcher.start()
        self.addCleanup(patcher.stop)
        server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=SERVER_PORT, log_level="warning"))
        serving = asyncio.create_task(server.serve())

        async def stop_serving():
            server.should_exit = True
            await serving

        self.addAsyncCleanup(stop_serving)
        async with asyncio.timeout(5):
            while not server.started:
                await asyncio.sleep(0.01)
        cookie = self.config.auth.cookie_name
        headers = {"Origin": self.origin, "Cookie": f"{cookie}={self.alex.cookies[cookie]}"}
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{SERVER_PORT}", headers=headers) as browser:
            async with browser.stream("POST", f"/api/conversations/{chat}/messages",
                                      json={"content": "Hello"}) as response:
                self.assertEqual(response.status_code, 200)
                async for line in response.aiter_lines():
                    if line.startswith("event: delta"):
                        break
        async with asyncio.timeout(5):
            await closed.wait()
        self.assertIsNotNone(self.app.state.replies.running(chat))
        self.fakes.gate.set()
        await self.written(chat)
        last = (await self.path(chat))[-1]
        self.assertEqual((last["state"], last["content"]), ("complete", "Half"))


def load_tests(loader, tests, pattern):
    """ChatTest's tests, and ReplyTest's own, which would otherwise run
    ChatTest's again."""
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(ChatTest))
    for name in loader.getTestCaseNames(ReplyTest):
        if name in vars(ReplyTest):
            suite.addTest(ReplyTest(name))
    return suite


if __name__ == "__main__":
    unittest.main()
