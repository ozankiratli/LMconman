"""Tests of finding out what a connection's models can do, against the
database the configuration in LMCONMAN_CONFIG_DIR names, rebuilt before each
test, with the made-up servers of fake_servers.py answering in the test's own
process. Every password is made up.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_find_out.py'
"""

import base64
import json
import struct
import unittest
import wave
from unittest import mock
from urllib.parse import urlsplit

import httpx

import scratch
from fake_servers import EXPLAINED, HEARD_BADLY, HEARD_WELL, FakeServers
from lmconman import config as configuration
from lmconman import find_out, meter, passwords
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"


def pictures(body: dict) -> list[str]:
    """The image URLs among the parts of a chat request's BODY."""
    return [part["image_url"]["url"] for message in body["messages"] if isinstance(message["content"], list)
            for part in message["content"] if part.get("type") == "image_url"]


def audio_parts(body: dict) -> list[dict]:
    """The input_audio parts among the parts of a chat request's BODY."""
    return [part for message in body["messages"] if isinstance(message["content"], list)
            for part in message["content"] if part.get("type") == "input_audio"]


class VerdictTest(unittest.TestCase):
    def test_what_a_failure_records(self):
        self.assertIs(find_out.verdict(None), True)
        for refusal in ("http_400: bad", "http_404", "http_405", "http_415", "http_422",
                        "http_501: The current model does not support audio input.", "image_unseen: Hi",
                        "speech_unheard: Explain this.", "speech_unheard", "audio_undescribed: Explain this"):
            self.assertIs(find_out.verdict(refusal), False, refusal)
        for failure in ("http_401", "http_403", "http_429", "http_500: audio input is not supported", "http_502",
                        "unreachable", "timed_out", "unexpected_answer", "server_error: x"):
            self.assertIsNone(find_out.verdict(failure), failure)


class SpeechTest(unittest.IsolatedAsyncioTestCase):
    def test_the_clip_is_spoken_from_the_text_as_whisper_takes_it(self):
        with wave.open(str(find_out.CLIP)) as clip:
            self.assertEqual((clip.getframerate(), clip.getnchannels(), clip.getsampwidth()), (16000, 1, 2))
            self.assertGreater(clip.getnframes() / clip.getframerate(), 5)
        data, pos, comment = find_out.CLIP.read_bytes(), 12, None
        while pos < len(data):
            kind, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
            if kind == b"LIST" and data[pos + 8:pos + 16] == b"INFOICMT":
                length = struct.unpack("<I", data[pos + 16:pos + 20])[0]
                comment = data[pos + 20:pos + 20 + length].rstrip(b"\x00").decode()
            pos += 8 + size + size % 2
        self.assertEqual(comment, find_out.SPEECH)

    def test_accuracy_is_the_share_of_the_texts_words_in_order(self):
        spoken = find_out.words(find_out.SPEECH)
        self.assertEqual(len(spoken), 30)
        self.assertEqual(find_out.accuracy(find_out.SPEECH.upper()), 100)
        self.assertEqual(find_out.accuracy(HEARD_WELL), 93)
        self.assertEqual(find_out.accuracy(HEARD_BADLY), 6)
        self.assertLess(find_out.accuracy(" ".join(reversed(spoken))), find_out.HEARD)
        self.assertEqual(find_out.accuracy(""), 0)

    async def heard(self, text: str) -> tuple:
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"text": text}))
        target = {"model_name": "w", "base_url": "http://w.example.lan/v1", "protocol": "openai",
                  "connect_timeout": 5, "answer_timeout": 5}
        async with httpx.AsyncClient(transport=transport) as http:
            return await find_out.transcribes(http, target, None)

    async def test_half_of_the_words_transcribes_and_less_does_not(self):
        spoken = find_out.words(find_out.SPEECH)
        self.assertEqual(await self.heard(" ".join(spoken[:15])), (None, 50))
        self.assertEqual(await self.heard(" ".join(spoken[:14])), ("speech_unheard: " + " ".join(spoken[:14]), 46))
        self.assertEqual(await self.heard(" \n "), ("speech_unheard", 0))


class WindowSearchTest(unittest.IsolatedAsyncioTestCase):
    def test_a_try_is_its_length_in_estimated_tokens(self):
        for length in (1, 7, 4096):
            self.assertEqual(meter.estimate([{"content": find_out.filler(length)}]), length)
            self.assertEqual(len(find_out.filler(length).encode()), length * meter.BYTES_PER_TOKEN)

    async def test_a_model_that_refuses_every_try_has_no_window(self):
        lengths = []

        def refuse(request: httpx.Request) -> httpx.Response:
            lengths.append(len(json.loads(request.content)["messages"][0]["content"]) // meter.BYTES_PER_TOKEN)
            return httpx.Response(400, json={"error": {"message": "no"}})

        target = {"model_name": "m", "base_url": "http://m.example.lan/v1", "protocol": "openai",
                  "connect_timeout": 5, "answer_timeout": 5}
        async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as http:
            self.assertEqual(await find_out.window(http, target, None, 4096), ("http_400: no", None, 8))
        self.assertEqual(lengths, [4096, 1365, 455, 151, 50, 16, 5, 1])

    async def test_a_window_of_a_few_tokens_ends_one_token_apart(self):
        lengths = []

        def answer(request: httpx.Request) -> httpx.Response:
            length = len(json.loads(request.content)["messages"][0]["content"]) // meter.BYTES_PER_TOKEN
            lengths.append(length)
            if len(lengths) > 30:
                raise RuntimeError(f"still trying: {lengths[-6:]}")
            if length > 8:
                return httpx.Response(400, json={"error": {"message": "too long"}})
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")

        target = {"model_name": "m", "base_url": "http://m.example.lan/v1", "protocol": "openai",
                  "connect_timeout": 5, "answer_timeout": 5}
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
            self.assertEqual(await find_out.window(http, target, None, 4096), (None, 8, 11))
        self.assertEqual(lengths, [4096, 1365, 455, 151, 50, 16, 5, 10, 7, 8, 9])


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
        response = await self.alex.post(f"/api/connections/{connection_id}/check")
        self.assertIsNone(response.json()["connection"]["check_error"], response.text)
        return connection_id

    async def find_out(self, connection_id: int, **body) -> dict:
        response = await self.alex.post(f"/api/connections/{connection_id}/find-out", json=body or None)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    @staticmethod
    def by_name(rows: list[dict]) -> dict:
        return {row["name"]: row for row in rows}

    def tries(self, host: str, model: str) -> list[int]:
        """The lengths, in estimated tokens, of the window search's tries sent
        to MODEL on the server HOST, in order."""
        return [len(body["messages"][0]["content"].encode()) // meter.BYTES_PER_TOKEN
                for body in (json.loads(r.content) for r in self.fakes.requests
                             if r.url.host.startswith(host + ".") and r.url.path == "/v1/chat/completions")
                if body["model"] == model and isinstance(body["messages"][0]["content"], str)
                and body["messages"][0]["content"] != "Hello"]

    def windows(self, found: dict) -> dict:
        """The window tests' outcomes in FOUND, by model: whether each found a
        window, its failure, the window and the number of tries."""
        return {t["name"]: (t["succeeded"], t["answer"], t["window"], t["tries"])
                for t in found["tests"] if t["test"] == "context"}

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_on_a_router_chat_is_found_by_testing_and_what_a_loaded_model_reports_is_recorded(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        before = self.by_name((await self.alex.get(f"/api/connections/{router}/models")).json())
        self.assertEqual((before["c"]["reported_images"], before["c"]["reported_context"]), (None, None))
        found = await self.find_out(router)
        chat = {t["name"]: t["succeeded"] for t in found["tests"] if t["test"] == "chat"}
        self.assertEqual(chat, {"a": True, "b": True, "c": True})
        speech = [t for t in found["tests"] if t["test"] == "speech"]
        self.assertEqual([(t["succeeded"], t["answer"]) for t in speech], [(False, "http_404")] * 3)
        models = self.by_name(found["models"])
        self.assertEqual([models[n]["tested_chat"] for n in "abc"], [True, True, True])
        self.assertEqual([models[n]["tested_speech"] for n in "abc"], [False, False, False])
        self.assertEqual((models["c"]["reported_images"], models["c"]["reported_context"]), (True, 2048))
        self.assertEqual([(t["name"], t["succeeded"]) for t in found["tests"] if t["test"] == "images"], [("c", True)])
        self.assertEqual(models["c"]["tested_images"], True)
        seen = self.by_name((await self.sam.get("/api/models")).json())
        self.assertEqual([seen[n]["chat"] for n in "abc"], [True, True, True])
        self.assertIs(seen["c"]["speech"], False)

    async def test_on_a_server_holding_one_model_each_window_is_recorded_while_its_model_is_loaded(self):
        self.fakes.router_loaded = {"a"}
        self.fakes.router_holds_one = True
        router = await self.checked("router", "http://router.example.lan/v1")
        found = await self.find_out(router, guess=4096)
        self.assertEqual(self.windows(found), {})
        models = self.by_name(found["models"])
        self.assertEqual([models[n]["reported_context"] for n in "abc"], [4096, 8192, 2048])

    async def test_every_test_of_a_model_its_windows_included_comes_before_the_next_models(self):
        vision = await self.checked("vision", "http://vision.example.lan/v1")
        found = await self.find_out(vision, guess=4096)
        self.assertEqual([(t["name"], t["test"]) for t in found["tests"]],
                         [("blind", "chat"), ("blind", "images"), ("blind", "speech"), ("blind", "context"),
                          ("sees", "chat"), ("sees", "images"), ("sees", "speech"), ("sees", "context")])
        asked = [json.loads(r.content)["model"] for r in self.fakes.requests if r.url.path == "/v1/chat/completions"]
        self.assertEqual([m for n, m in enumerate(asked) if n == 0 or asked[n - 1] != m], ["blind", "sees"])

    async def test_the_tests_are_the_smallest_requests(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        await self.find_out(router, guess=4096)
        chat = [json.loads(r.content) for r in self.fakes.requests if r.url.path == "/v1/chat/completions"]
        self.assertEqual([(body["model"], body["max_completion_tokens"]) for body in chat if not pictures(body)],
                         [("a", 1), ("b", 1), ("c", 1)])
        shown = [body for body in chat if pictures(body)]
        self.assertEqual([(body["model"], body["max_completion_tokens"], len(pictures(body))) for body in shown],
                         [("c", 32, 1), ("c", 32, 1)])
        self.assertNotEqual(*[pictures(body)[0] for body in shown])
        audio = [r for r in self.fakes.requests if r.url.path == "/v1/audio/transcriptions"]
        self.assertEqual(len(audio), 3)
        self.assertIn(find_out.CLIP.read_bytes(), audio[0].content)
        self.assertIn(b'filename="find_out.wav"', audio[0].content)
        self.assertIn(b'name="model"', audio[0].content)

    async def test_a_plain_server_is_found_to_transcribe_and_its_failed_chat_says_why(self):
        gateway = await self.checked("gateway", "http://openai.example.lan/v1")
        found = await self.find_out(gateway)
        outcomes = {(t["name"], t["test"]): (t["succeeded"], t["answer"], t["accuracy"]) for t in found["tests"]}
        self.assertEqual(outcomes[("whisper-1", "speech")], (True, None, 93))
        self.assertEqual(outcomes[("qwen3-4b", "speech")], (False, f"speech_unheard: {HEARD_BADLY}", 6))
        self.assertEqual(outcomes[("whisper-1", "chat")], (False, "http_404: not found", None))
        models = self.by_name(found["models"])
        self.assertEqual((models["whisper-1"]["tested_speech"], models["whisper-1"]["tested_chat"]), (True, False))
        self.assertIs(models["qwen3-4b"]["tested_speech"], False)

    async def test_describing_audio_is_off_and_when_on_is_shown_and_not_recorded(self):
        hearing = await self.checked("hearing", "http://hearing.example.lan/v1")
        found = await self.find_out(hearing)
        self.assertEqual([t for t in found["tests"] if t["test"] == "describes"], [])
        self.assertEqual([body for body in self.fakes.bodies("/v1/chat/completions") if audio_parts(body)], [])
        tested = [{k: v for k, v in m.items() if k.startswith("tested_")} for m in found["models"]]
        with mock.patch.object(find_out, "DESCRIBING", True):
            found = await self.find_out(hearing)
        self.assertEqual([(t["name"], t["test"], t["succeeded"], t["answer"], t["accuracy"]) for t in found["tests"]], [
            ("deaf", "describes", False, "http_400: unsupported content part 'input_audio'", None),
            ("echoes", "describes", False, f"audio_undescribed: {find_out.SPEECH[:100]}", 100),
            ("hears", "describes", True, None, find_out.accuracy(EXPLAINED)),
            ("ignores", "describes", False, "audio_undescribed: Hi", 0)])
        self.assertEqual([{k: v for k, v in m.items() if k.startswith("tested_")} for m in found["models"]], tested)
        sent = [body for body in self.fakes.bodies("/v1/chat/completions") if audio_parts(body)]
        clip = {"type": "input_audio", "input_audio": {"data": base64.b64encode(find_out.CLIP.read_bytes()).decode(),
                                                        "format": "wav"}}
        self.assertEqual([(body["model"], body["messages"][0]["content"], body["max_completion_tokens"])
                          for body in sent],
                         [(name, [clip], find_out.DESCRIBE_LIMIT) for name in ("deaf", "echoes", "hears", "ignores")])

    async def test_what_is_known_is_not_tested(self):
        box = await self.checked("box", "http://ollama.example.lan:11434")
        found = await self.find_out(box)
        self.assertEqual([(t["name"], t["test"]) for t in found["tests"]], [("old-model", "chat")])
        self.assertFalse(found["tests"][0]["succeeded"])
        llama = await self.checked("pi", "http://llama.example.lan:8080/v1")
        model = (await self.alex.get(f"/api/connections/{llama}/models")).json()[0]
        await self.alex.put(f"/api/models/{model['model_id']}", json={"speech": False})
        found = await self.find_out(llama)
        self.assertEqual([(t["test"], t["succeeded"]) for t in found["tests"]], [("chat", True)])
        self.assertEqual((await self.find_out(llama))["tests"], [])

    async def test_a_model_that_names_a_pictures_color_reads_images_and_one_that_drops_it_does_not(self):
        vision = await self.checked("vision", "http://vision.example.lan/v1")
        found = await self.find_out(vision)
        outcomes = {(t["name"], t["test"]): (t["succeeded"], t["answer"]) for t in found["tests"]}
        self.assertEqual(outcomes[("sees", "images")], (True, None))
        self.assertEqual(outcomes[("blind", "images")], (False, "image_unseen: Hi"))
        models = self.by_name(found["models"])
        self.assertEqual((models["sees"]["tested_images"], models["blind"]["tested_images"]), (True, False))
        seen = self.by_name((await self.sam.get("/api/models")).json())
        self.assertEqual((seen["sees"]["images"], seen["blind"]["images"]), (True, False))
        asked = [json.loads(r.content) for r in self.fakes.requests
                 if r.url.path == "/v1/chat/completions" and pictures(json.loads(r.content))]
        self.assertEqual([(body["model"], [part["type"] for part in body["messages"][0]["content"]],
                           body["messages"][0]["content"][1]["text"]) for body in asked],
                         [("blind", ["image_url", "text"], find_out.QUESTION),
                          ("sees", ["image_url", "text"], find_out.QUESTION),
                          ("sees", ["image_url", "text"], find_out.QUESTION)])
        self.assertNotEqual(pictures(asked[1]), pictures(asked[2]))

    async def test_a_window_nothing_gives_is_found_by_a_search_and_counted_by_the_server(self):
        vision = await self.checked("vision", "http://vision.example.lan/v1")
        self.assertEqual(self.windows(await self.find_out(vision)), {})
        self.assertEqual(self.tries("vision", "sees"), [])
        found = await self.find_out(vision, guess=4096)
        self.assertEqual(self.windows(found), {"blind": (True, None, 2867, 6), "sees": (True, None, 2867, 6)})
        self.assertEqual(self.tries("vision", "sees"), [4096, 1365, 2730, 3413, 3754, 3583])
        models = self.by_name(found["models"])
        self.assertEqual((models["sees"]["tested_context"], models["blind"]["tested_context"]), (2867, 2867))
        seen = self.by_name((await self.sam.get("/api/models")).json())
        self.assertEqual((seen["sees"]["context"], seen["blind"]["context"]), (2867, 2867))
        self.assertEqual(self.windows(await self.find_out(vision, guess=4096)), {})
        response = await self.alex.post(f"/api/connections/{vision}/find-out",
                                        json={"model_id": models["sees"]["model_id"], "guess": 100})
        self.assertEqual(self.windows(response.json()), {"sees": (True, None, 2992, 11)})
        self.assertEqual(self.tries("vision", "sees")[6:], [100, 600, 3600, 21600, 12600, 8100, 5850, 4725, 4162,
                                                            3881, 3740])
        self.assertEqual(self.by_name(response.json()["models"])["sees"]["tested_context"], 2992)
        await self.alex.put(f"/api/models/{models['sees']['model_id']}", json={"context": 4096})
        response = await self.alex.post(f"/api/connections/{vision}/find-out",
                                        json={"model_id": models["sees"]["model_id"], "guess": 4096})
        self.assertEqual(self.windows(response.json()), {})

    async def test_a_window_the_server_does_not_count_is_the_estimate(self):
        hearing = await self.checked("hearing", "http://hearing.example.lan/v1")
        found = await self.find_out(hearing, guess=4096)
        self.assertEqual(self.windows(found)["hears"], (True, None, 1961, 7))
        self.assertEqual(self.tries("hearing", "hears"), [4096, 1365, 2730, 2047, 1706, 1876, 1961])
        self.assertEqual(self.by_name(found["models"])["hears"]["tested_context"], 1961)

    async def test_a_search_nothing_refuses_or_a_server_error_ends_records_no_window(self):
        boundless = await self.checked("boundless", "http://boundless.example.lan/v1")
        found = await self.find_out(boundless, guess=4096)
        self.assertEqual(self.windows(found), {"endless": (False, "window_unbounded", None, 5),
                                               "fragile": (False, "http_500: out of memory", None, 1)})
        self.assertEqual(self.tries("boundless", "endless"), [4096, 24576, 147456, 884736, find_out.WINDOW_CEILING])
        models = self.by_name(found["models"])
        self.assertEqual((models["endless"]["tested_context"], models["fragile"]["tested_context"]), (None, None))

    async def test_a_guess_below_one_is_refused(self):
        vision = await self.checked("vision", "http://vision.example.lan/v1")
        sent = len(self.fakes.requests)
        self.assertRefused(await self.alex.post(f"/api/connections/{vision}/find-out", json={"guess": 0}),
                           400, "guess_invalid")
        self.assertEqual(len(self.fakes.requests), sent)

    async def test_a_model_that_does_not_chat_is_not_shown_a_picture(self):
        gateway = await self.checked("gateway", "http://openai.example.lan/v1")
        models = self.by_name((await self.alex.get(f"/api/connections/{gateway}/models")).json())
        await self.alex.put(f"/api/models/{models['whisper-1']['model_id']}", json={"chat": False})
        found = await self.find_out(gateway)
        self.assertEqual(sorted((t["name"], t["test"]) for t in found["tests"]),
                         [("qwen3-4b", "chat"), ("qwen3-4b", "speech"), ("whisper-1", "speech")])

    async def test_a_failure_that_says_nothing_of_the_model_records_nothing(self):
        crash = await self.checked("crash", "http://crash.example.lan/v1")
        found = await self.find_out(crash, guess=4096)
        self.assertEqual([(t["test"], t["succeeded"], t["answer"].split(":")[0]) for t in found["tests"]],
                         [("chat", False, "http_500"), ("speech", False, "http_500")])
        model = self.by_name(found["models"])["broken-model"]
        self.assertEqual((model["tested_chat"], model["tested_speech"], model["tested_images"]), (None, None, None))
        self.assertEqual([(t["test"]) for t in (await self.find_out(crash))["tests"]], ["chat", "speech"])

    async def test_a_models_own_find_out_tests_again_what_was_tested(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        await self.find_out(router)
        self.assertEqual((await self.find_out(router))["tests"], [])
        models = self.by_name((await self.alex.get(f"/api/connections/{router}/models")).json())
        response = await self.alex.post(f"/api/connections/{router}/find-out",
                                        json={"model_id": models["b"]["model_id"]})
        self.assertEqual([(t["name"], t["test"]) for t in response.json()["tests"]], [("b", "chat"), ("b", "speech")])
        await self.alex.put(f"/api/models/{models['a']['model_id']}", json={"chat": True})
        response = await self.alex.post(f"/api/connections/{router}/find-out",
                                        json={"model_id": models["a"]["model_id"]})
        self.assertEqual([(t["name"], t["test"]) for t in response.json()["tests"]], [("a", "speech")])

    async def test_one_model_is_found_out_alone(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        models = self.by_name((await self.alex.get(f"/api/connections/{router}/models")).json())
        response = await self.alex.post(f"/api/connections/{router}/find-out",
                                        json={"model_id": models["b"]["model_id"]})
        self.assertEqual(response.status_code, 200, response.text)
        found = response.json()
        self.assertEqual([(t["name"], t["test"]) for t in found["tests"]], [("b", "chat"), ("b", "speech")])
        tested = self.by_name(found["models"])
        self.assertEqual([tested[n]["tested_chat"] for n in "abc"], [None, True, None])
        gateway = await self.checked("gateway", "http://openai.example.lan/v1")
        elsewhere = (await self.alex.get(f"/api/connections/{gateway}/models")).json()[0]["model_id"]
        self.assertRefused(await self.alex.post(f"/api/connections/{router}/find-out",
                                                json={"model_id": elsewhere}), 404, "no_such_model")

    async def test_a_member_cannot_find_out(self):
        router = await self.checked("router", "http://router.example.lan/v1")
        self.assertRefused(await self.sam.post(f"/api/connections/{router}/find-out"), 403, "not_admin")
        self.assertEqual([r for r in self.fakes.requests if r.url.path == "/v1/chat/completions"], [])

    async def test_a_connection_never_checked_has_no_protocol_to_test_with(self):
        response = await self.alex.post("/api/admin/connections",
                                        json={"name": "new", "base_url": "http://router.example.lan/v1"})
        connection_id = response.json()["connection_id"]
        self.assertRefused(await self.alex.post(f"/api/connections/{connection_id}/find-out"),
                           400, "protocol_unknown")


if __name__ == "__main__":
    unittest.main()
