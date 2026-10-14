"""Tests of the speech endpoints, against the database the configuration in
LMCONMAN_CONFIG_DIR names, rebuilt before each test, its storage folder, where
each test removes the folders of the accounts it made, and the made-up model
servers of fake_servers.py, in the test's own process; no request leaves it.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_speech.py'
"""

import dataclasses
import unittest
from unittest import mock
from urllib.parse import urlsplit

import httpx

import scratch
from fake_servers import KEY, FakeServers
from lmconman import config as configuration
from lmconman import passwords, storage
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"made-up audio" * 10
AUDIO = {
    "flac": b"fLaC" + b"made-up audio" * 10,
    "ogg": b"OggS" + b"made-up audio" * 10,
    "webm": b"\x1a\x45\xdf\xa3" + b"made-up audio" * 10,
    "m4a": b"\x00\x00\x00\x20ftypM4A " + b"made-up audio" * 10,
    "mp3": b"ID3\x04\x00" + b"made-up audio" * 10,
}
MP3_FRAME = b"\xff\xfb\x90\x64" + b"made-up audio" * 10
ADTS = b"\xff\xf1\x50\x80" + b"made-up audio" * 10


def setUpModule():
    scratch.require()


class SpeechTest(unittest.IsolatedAsyncioTestCase):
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
        for name, base_url in (("gateway", "http://openai.example.lan/v1"), ("box", "http://ollama.example.lan:11434"),
                               ("crash", "http://crash.example.lan/v1")):
            response = await self.alex.post("/api/admin/connections", json={"name": name, "base_url": base_url})
            self.connections[name] = response.json()["connection_id"]
        await self.alex.post("/api/admin/connections/check-all")
        self.models = {m["name"]: m["model_id"] for m in (await self.alex.get("/api/models")).json()}
        self.whisper = self.models["whisper-1"]

    def browser(self, app=None) -> httpx.AsyncClient:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app or self.app),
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

    def on_disk(self, client: httpx.AsyncClient) -> list[str]:
        """The files in the account's folder, by their paths inside it."""
        folder = storage.account_folder(self.config, client.account_id)
        return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()) if folder.exists() else []

    def sent(self) -> bytes:
        """The body of the last transcription request a made-up server received."""
        return [r for r in self.fakes.requests if r.url.path == "/v1/audio/transcriptions"][-1].content

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def transcribe(self, content, model_id: int | None = None, client=None, **params) -> httpx.Response:
        return await (client or self.alex).post(
            "/api/transcriptions", params={"model_id": model_id or self.whisper, **params}, content=content)

    async def test_a_transcription_keeps_the_audio_and_its_transcript(self):
        await self.alex.put(f"/api/admin/connections/{self.connections['gateway']}/key", json={"api_key": KEY})
        response = await self.transcribe(WAV, language="en", name="meeting.wav")
        self.assertEqual(response.status_code, 200, response.text)
        answer = response.json()
        self.assertEqual(answer["text"], "A made-up transcript.")
        self.assertEqual((answer["audio"]["name"], answer["audio"]["size"], answer["audio"]["mime_type"]),
                         ("meeting.wav", len(WAV), "audio/wav"))
        self.assertEqual((answer["transcript"]["name"], answer["transcript"]["mime_type"]), ("meeting.txt", "text/plain"))
        body = self.sent()
        for field in (b'name="model"\r\n\r\nwhisper-1', b'name="language"\r\n\r\nen',
                      b'name="response_format"\r\n\r\njson', b'filename="audio.wav"', WAV):
            self.assertIn(field, body)
        request = [r for r in self.fakes.requests if r.url.path == "/v1/audio/transcriptions"][-1]
        self.assertEqual(request.headers["authorization"], f"Bearer {KEY}")
        listed = {f["kind"]: f for f in (await self.alex.get("/api/files")).json()}
        self.assertEqual(set(listed), {"audio", "transcript"})
        transcript = await self.alex.get(f"/api/files/{answer['transcript']['file_id']}")
        self.assertEqual(transcript.content, b"A made-up transcript.")
        self.assertTrue(transcript.headers["content-disposition"].startswith("attachment"))
        audio = await self.alex.get(f"/api/files/{answer['audio']['file_id']}")
        self.assertEqual(audio.content, WAV)
        self.assertEqual(len(self.on_disk(self.alex)), 2)

    async def test_a_dictation_keeps_nothing(self):
        response = await self.alex.post("/api/dictations", params={"model_id": self.whisper}, content=WAV)
        self.assertEqual(response.json(), {"text": "A made-up transcript."})
        self.assertNotIn(b'name="language"', self.sent())
        self.assertEqual(((await self.alex.get("/api/files")).json(), self.on_disk(self.alex)), ([], []))

    async def test_the_type_comes_from_the_bytes(self):
        for extension, content in [*AUDIO.items(), ("mp3", MP3_FRAME)]:
            response = await self.alex.post("/api/dictations", params={"model_id": self.whisper}, content=content)
            self.assertEqual(response.status_code, 200, (extension, response.text))
            self.assertIn(f'filename="audio.{extension}"'.encode(), self.sent())
        for content in (ADTS, b"plain text, not audio", b""):
            self.assertRefused(await self.transcribe(content, name="a.wav"), 415, "file_type_invalid")
        self.assertEqual(self.on_disk(self.alex), [])

    async def test_a_model_that_does_not_transcribe_is_refused_before_the_audio(self):
        self.assertRefused(await self.transcribe(WAV, self.models["gemma4"]), 400, "model_does_not_transcribe")
        await self.alex.put(f"/api/admin/models/{self.models['gemma4']}", json={"speech": True})
        self.assertRefused(await self.transcribe(WAV, self.models["gemma4"]), 400, "model_does_not_transcribe")
        await self.alex.put(f"/api/admin/models/{self.whisper}", json={"speech": False})
        self.assertRefused(await self.transcribe(WAV), 400, "model_does_not_transcribe")
        self.assertRefused(await self.alex.post("/api/dictations", params={"model_id": self.whisper}, content=WAV),
                           400, "model_does_not_transcribe")
        self.assertEqual([r for r in self.fakes.requests if r.url.path == "/v1/audio/transcriptions"], [])
        self.assertEqual(self.on_disk(self.alex), [])

    async def test_a_transcription_that_fails_keeps_nothing(self):
        response = await self.transcribe(WAV, self.models["broken-model"], name="meeting.wav")
        self.assertEqual((response.status_code, response.json()),
                         (502, {"error": "transcription_failed", "reason": "http_500: model crashed"}))
        self.assertEqual(((await self.alex.get("/api/files")).json(), self.on_disk(self.alex)), ([], []))

    async def test_a_language_is_two_lowercase_letters(self):
        self.assertRefused(await self.transcribe(WAV, language="english"), 400, "language_invalid")
        self.assertRefused(await self.transcribe(WAV, language="EN"), 400, "language_invalid")

    async def test_audio_over_the_limit_is_refused_and_leaves_nothing(self):
        small = dataclasses.replace(self.config, storage=dataclasses.replace(self.config.storage, max_upload_mb=1))
        app = create_app(small)
        app.state.server_transport = self.fakes.transport()
        client = self.browser(app)
        client.cookies = self.alex.cookies
        too_big = WAV + b"x" * (1024 * 1024)
        self.assertRefused(await self.transcribe(too_big, client=client), 413, "file_too_large")

        async def streamed():
            for start in range(0, len(too_big), 64 * 1024):
                yield too_big[start:start + 64 * 1024]

        refused = await client.post("/api/dictations", params={"model_id": self.whisper}, content=streamed())
        self.assertRefused(refused, 413, "file_too_large")
        self.assertEqual(self.on_disk(self.alex), [])

    async def test_nothing_without_a_session(self):
        anonymous = self.browser()
        self.assertRefused(await self.transcribe(WAV, client=anonymous), 401, "session_invalid")


if __name__ == "__main__":
    unittest.main()
