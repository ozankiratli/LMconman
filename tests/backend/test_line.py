"""Tests of the backend's line for each connection, and of a server's own:
the line alone, in the test's own process; and through the application,
against the database the configuration in LMCONMAN_CONFIG_DIR names, rebuilt
before each test, and the made-up model servers of fake_servers.py, in the
test's own process. One test serves a made-up gateway with Uvicorn over a Unix
socket in a temporary folder, which takes no port, so that the answer timeout
is a real one.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_line.py'
"""

import asyncio
import json
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlsplit

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

import scratch
from fake_servers import FakeServers
from lmconman import config as configuration
from lmconman import line, passwords, storage
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"made-up audio" * 10


async def settle() -> None:
    """Lets every task that can run, run."""
    for _ in range(10):
        await asyncio.sleep(0)


class LineTest(unittest.IsolatedAsyncioTestCase):
    async def test_without_requests_at_a_time_every_request_has_its_turn_at_once(self):
        lines = line.Lines()
        tickets = [lines.ticket(1, None) for _ in range(3)]
        for ticket in tickets:
            self.assertEqual([ahead async for ahead in ticket.places()], [])

    async def test_one_at_a_time_in_the_order_they_came(self):
        lines = line.Lines()
        first, second, third = lines.ticket(1, 1), lines.ticket(1, 1), lines.ticket(1, 1)
        self.assertEqual([ahead async for ahead in first.places()], [])
        seen, turns = {"second": [], "third": []}, []

        async def wait(name, ticket):
            async for ahead in ticket.places():
                seen[name].append(ahead)
            turns.append(name)

        waits = [asyncio.create_task(wait("second", second))]
        await settle()
        waits.append(asyncio.create_task(wait("third", third)))
        await settle()
        self.assertEqual((seen, turns), ({"second": [1], "third": [2]}, []))
        self.assertEqual([ahead async for ahead in lines.ticket(2, 1).places()], [])
        first.leave()
        await settle()
        self.assertEqual((seen["third"], turns), ([2, 1], ["second"]))
        second.leave()
        await asyncio.gather(*waits)
        self.assertEqual(turns, ["second", "third"])
        third.leave()
        self.assertEqual([ahead async for ahead in lines.ticket(1, 1).places()], [])

    async def test_two_at_a_time(self):
        lines = line.Lines()
        first, second, third = lines.ticket(1, 2), lines.ticket(1, 2), lines.ticket(1, 2)
        self.assertEqual([ahead async for ahead in first.places()], [])
        self.assertEqual([ahead async for ahead in second.places()], [])
        seen = []
        waiting = asyncio.create_task(self.drain(third, seen))
        await settle()
        self.assertEqual((seen, waiting.done()), ([2], False))
        second.leave()
        await asyncio.wait_for(waiting, 1)
        self.assertEqual(seen, [2])

    async def drain(self, ticket, seen):
        async for ahead in ticket.places():
            seen.append(ahead)

    async def test_a_request_that_stops_waiting_leaves_the_line(self):
        lines = line.Lines()
        first, second, third = lines.ticket(1, 1), lines.ticket(1, 1), lines.ticket(1, 1)
        self.assertEqual([ahead async for ahead in first.places()], [])
        seen_second, seen_third = [], []
        stopping = asyncio.create_task(self.drain(second, seen_second))
        await settle()
        waiting = asyncio.create_task(self.drain(third, seen_third))
        await settle()
        stopping.cancel()
        await settle()
        self.assertEqual((seen_second, seen_third), ([1], [2, 1]))
        first.leave()
        await asyncio.wait_for(waiting, 1)


class LineThroughTheAppTest(unittest.IsolatedAsyncioTestCase):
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
        self.connections = {}
        for name, base_url in (("slow", "http://trickle.example.lan/v1"), ("queued", "http://queued.example.lan/v1"),
                               ("gateway", "http://openai.example.lan/v1")):
            response = await self.alex.post("/api/admin/connections", json={"name": name, "base_url": base_url})
            self.connections[name] = response.json()["connection_id"]
        await self.alex.post("/api/admin/connections/check-all")
        self.models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}

    async def signed_up(self, username: str) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                   base_url=self.config.server.public_url, headers={"Origin": self.origin})
        self.addAsyncCleanup(client.aclose)
        response = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
        self.assertEqual(response.status_code, 200, response.text)
        self.addCleanup(storage.remove_account_folder, self.config, (await client.get("/api/me")).json()["account_id"])
        return client

    async def at_a_time(self, name: str, base_url: str, requests: int | None, answer_timeout: int = 300) -> None:
        response = await self.alex.put(f"/api/connections/{self.connections[name]}",
                                       json={"name": name, "base_url": base_url, "protocol": "openai",
                                             "connect_timeout": 5, "answer_timeout": answer_timeout,
                                             "requests_at_a_time": requests})
        self.assertEqual(response.status_code, 200, response.text)

    async def conversation(self, model: str) -> int:
        response = await self.alex.post("/api/conversations", json={"model_id": self.models[model]})
        return response.json()["conversation_id"]

    async def send(self, conversation_id: int, content: str) -> list[tuple[str, dict]]:
        response = await self.alex.post(f"/api/conversations/{conversation_id}/messages", json={"content": content})
        self.assertEqual(response.status_code, 200, response.text)
        found = []
        for block in response.text.split("\n\n"):
            fields = dict(part.split(": ", 1) for part in block.splitlines() if ": " in part)
            if "event" in fields:
                found.append((fields["event"], json.loads(fields["data"])))
        return found

    def sent(self, host: str, path: str) -> list[httpx.Request]:
        return [r for r in self.fakes.requests if r.url.host == host and r.url.path == path]

    async def eventually(self, check, what: str) -> None:
        async with asyncio.timeout(5):
            while not await check():
                await asyncio.sleep(0.01)

    async def test_a_reply_waits_its_turn_in_its_connections_line_and_says_its_place(self):
        await self.at_a_time("slow", "http://trickle.example.lan/v1", 1)
        one, two = await self.conversation("slow-model"), await self.conversation("slow-model")
        chats = lambda: self.sent("trickle.example.lan", "/v1/chat/completions")  # noqa: E731
        first = asyncio.create_task(self.send(one, "One"))

        async def first_sent():
            return len(chats()) == 1

        await self.eventually(first_sent, "the first reply sent")
        second = asyncio.create_task(self.send(two, "Two"))

        async def second_stored():
            return bool((await self.alex.get(f"/api/conversations/{two}/messages")).json())

        await self.eventually(second_stored, "the second message stored")
        await asyncio.sleep(0.2)
        self.assertEqual(len(chats()), 1)
        self.fakes.gate.set()
        first_events, second_events = await asyncio.gather(first, second)
        self.assertEqual([name for name, _ in second_events], ["user", "queue", "queue", "delta", "done"])
        self.assertEqual([data["ahead"] for name, data in second_events if name == "queue"], [1, 0])
        self.assertNotIn("queue", [name for name, _ in first_events])
        self.assertEqual(len(chats()), 2)

    async def test_a_servers_own_places_are_passed_on(self):
        events = await self.send(await self.conversation("queued-model"), "Hello")
        self.assertEqual([(name, data.get("ahead", data.get("content"))) for name, data in events[:5]],
                         [("user", None), ("queue", 2), ("queue", 1), ("queue", 0), ("delta", "Your turn")])
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(self.sent("queued.example.lan", "/v1/chat/completions")[-1].headers.get("x-queue-place"), "1")

    async def test_an_error_at_its_turn_fails_the_reply_as_its_status_would(self):
        events = await self.send(await self.conversation("refused-model"), "Hello")
        self.assertEqual([name for name, _ in events], ["user", "queue", "queue", "failed"])
        self.assertEqual(events[-1][1]["error"], "http_400: prompt is too long")

    async def test_transcriptions_and_find_out_wait_their_turn(self):
        gateway = self.connections["gateway"]
        await self.at_a_time("gateway", "http://openai.example.lan/v1", 1)
        before = len(self.fakes.requests)
        async with self.app.state.lines.turn(gateway, 1):
            transcribing = asyncio.create_task(self.alex.post(
                "/api/transcriptions", params={"model_id": self.models["whisper-1"]}, content=WAV))
            finding = asyncio.create_task(self.alex.post(f"/api/connections/{gateway}/find-out", json={}))
            await asyncio.sleep(0.3)
            self.assertEqual([r.url.path for r in self.fakes.requests[before:]], [])
        transcribed, found = await asyncio.gather(transcribing, finding)
        self.assertEqual((transcribed.status_code, found.status_code), (200, 200), (transcribed.text, found.text))
        self.assertEqual(transcribed.json()["text"], "A made-up transcript.")
        self.assertTrue(self.sent("openai.example.lan", "/v1/audio/transcriptions"))

    async def test_the_wait_in_a_servers_line_does_not_count_against_the_answer_timeout(self):
        async def models(request):
            return JSONResponse({"object": "list", "data": [{"id": "patient-model", "object": "model"},
                                                            {"id": "silent-model", "object": "model"}]})

        async def chat(request):
            body = await request.json()

            async def lines():
                if body["model"] == "patient-model":
                    for place in (3, 2, 1, 0):
                        yield f": queue-place {place}\n\n"
                        if place:
                            await asyncio.sleep(0.4)
                else:
                    await asyncio.sleep(1.6)
                yield 'data: {"choices": [{"index": 0, "delta": {"content": "Waited"}}]}\n\ndata: [DONE]\n\n'

            return StreamingResponse(lines(), media_type="text/event-stream")

        class Unclosed(httpx.AsyncBaseTransport):
            def __init__(self, inner: httpx.AsyncBaseTransport):
                self.inner = inner

            async def handle_async_request(self, request):
                return await self.inner.handle_async_request(request)

            async def aclose(self):
                pass

        gateway = Starlette(routes=[Route("/v1/models", models), Route("/v1/chat/completions", chat, methods=["POST"])])
        with tempfile.TemporaryDirectory() as folder:
            server = uvicorn.Server(uvicorn.Config(gateway, uds=f"{folder}/gateway.sock", log_level="warning",
                                                   lifespan="off"))
            serving = asyncio.create_task(server.serve())
            inner = httpx.AsyncHTTPTransport(uds=f"{folder}/gateway.sock")
            try:
                async with asyncio.timeout(5):
                    while not server.started:
                        await asyncio.sleep(0.01)
                self.app.state.server_transport = Unclosed(inner)
                await self.at_a_time("gateway", "http://gateway.example.lan/v1", None, answer_timeout=1)
                checked = await self.alex.post(f"/api/connections/{self.connections['gateway']}/check")
                self.assertEqual(checked.status_code, 200, checked.text)
                self.models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}
                patient = await self.send(await self.conversation("patient-model"), "Hello")
                self.assertEqual([data["ahead"] for name, data in patient if name == "queue"], [3, 2, 1, 0])
                self.assertEqual((patient[-2], patient[-1][0]), (("delta", {"content": "Waited", "reasoning": ""}),
                                                                 "done"))
                silent = await self.send(await self.conversation("silent-model"), "Hello")
                self.assertEqual(silent[-1], ("failed", {"message_id": silent[-1][1]["message_id"],
                                                         "error": "timed_out"}))
            finally:
                server.should_exit = True
                await serving
                await inner.aclose()


if __name__ == "__main__":
    unittest.main()
