"""Tests of the file endpoints, against the database the configuration in
LMCONMAN_CONFIG_DIR names, rebuilt before each test, and the storage folder it
names, where each test removes the folders of the accounts it made.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_files.py'
"""

import dataclasses
import unittest
from unittest import mock
from urllib.parse import urlsplit

import httpx

import scratch
from lmconman import config as configuration
from lmconman import passwords, storage
from lmconman.app import create_app

STRONG = "Correct-Horse-42-Battery!"
PNG = b"\x89PNG\r\n\x1a\n" + b"made-up image data" * 10
JPEG = b"\xff\xd8\xff\xe0" + b"made-up image data" * 10
GIF = b"GIF89a" + b"made-up image data" * 10


def setUpModule():
    scratch.require()


class FilesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch.rebuild()
        patcher = mock.patch.object(passwords, "N", 2**10)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncSetUp(self):
        self.config = configuration.load()
        self.app = create_app(self.config)
        public = urlsplit(self.config.server.public_url)
        self.origin = f"{public.scheme}://{public.netloc}"
        self.alex = await self.signed_up("alex")
        self.sam = await self.signed_up("sam")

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

    async def upload(self, client: httpx.AsyncClient, content, name: str = "cat.png") -> httpx.Response:
        return await client.post("/api/files", params={"name": name}, content=content)

    def on_disk(self, client: httpx.AsyncClient) -> list[str]:
        """The files in the account's images folder, by name."""
        folder = storage.account_folder(self.config, client.account_id) / "images"
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def assertRefused(self, response: httpx.Response, status: int, key: str):
        self.assertEqual((response.status_code, response.json().get("error")), (status, key), response.text)

    async def test_an_image_is_uploaded_listed_read_and_deleted(self):
        response = await self.upload(self.alex, PNG, "holiday/cat.png")
        self.assertEqual(response.status_code, 200, response.text)
        uploaded = response.json()
        self.assertEqual((uploaded["kind"], uploaded["name"], uploaded["size"], uploaded["mime_type"]),
                         ("image", "cat.png", len(PNG), "image/png"))
        [stored] = self.on_disk(self.alex)
        self.assertRegex(stored, r"^[0-9a-f]{32}\.png$")
        listed = (await self.alex.get("/api/files")).json()
        self.assertEqual([(f["file_id"], f["path"], f["messages"]) for f in listed],
                         [(uploaded["file_id"], f"images/{stored}", 0)])
        read = await self.alex.get(f"/api/files/{uploaded['file_id']}")
        self.assertEqual((read.status_code, read.content, read.headers["content-type"]), (200, PNG, "image/png"))
        self.assertTrue(read.headers["content-disposition"].startswith("inline"))
        self.assertEqual(read.headers["x-content-type-options"], "nosniff")
        self.assertEqual(read.headers["content-security-policy"], "sandbox")
        deleted = await self.alex.delete(f"/api/files/{uploaded['file_id']}")
        self.assertEqual(deleted.json(), {"deleted": uploaded["file_id"], "removed": True})
        self.assertEqual((self.on_disk(self.alex), (await self.alex.get("/api/files")).json()), ([], []))

    async def test_the_type_comes_from_the_bytes_not_the_name(self):
        jpeg = (await self.upload(self.alex, JPEG, "photo.png")).json()
        gif = (await self.upload(self.alex, GIF, "anim")).json()
        self.assertEqual((jpeg["mime_type"], gif["mime_type"]), ("image/jpeg", "image/gif"))
        self.assertTrue(any(name.endswith(".jpg") for name in self.on_disk(self.alex)))
        self.assertRefused(await self.upload(self.alex, b"<svg xmlns='http://www.w3.org/2000/svg'/>", "a.png"),
                           415, "file_type_invalid")
        self.assertRefused(await self.upload(self.alex, b"", "empty.png"), 415, "file_type_invalid")
        self.assertEqual(len(self.on_disk(self.alex)), 2)

    async def test_a_name_loses_its_folders_and_control_characters(self):
        named = (await self.upload(self.alex, PNG, "..\\..\\evil\x07 name.png")).json()
        unnamed = (await self.upload(self.alex, PNG, "  ")).json()
        self.assertEqual((named["name"], unnamed["name"]), ("evil name.png", "image.png"))

    async def test_an_upload_over_the_limit_is_refused_and_leaves_nothing(self):
        small = dataclasses.replace(self.config, storage=dataclasses.replace(self.config.storage, max_upload_mb=1))
        client = self.browser(create_app(small))
        client.cookies = self.alex.cookies
        too_big = PNG + b"x" * (1024 * 1024)
        self.assertRefused(await self.upload(client, too_big), 413, "file_too_large")

        async def streamed():
            for start in range(0, len(too_big), 64 * 1024):
                yield too_big[start:start + 64 * 1024]

        refused = await client.post("/api/files", params={"name": "cat.png"}, content=streamed())
        self.assertRefused(refused, 413, "file_too_large")
        self.assertEqual(self.on_disk(self.alex), [])
        fits = await self.upload(client, PNG + b"x" * (1024 * 1024 - len(PNG)))
        self.assertEqual(fits.status_code, 200, fits.text)

    async def test_another_person_cannot_read_or_delete_a_file(self):
        file_id = (await self.upload(self.alex, PNG)).json()["file_id"]
        self.assertRefused(await self.sam.get(f"/api/files/{file_id}"), 404, "no_such_file")
        self.assertRefused(await self.sam.delete(f"/api/files/{file_id}"), 404, "no_such_file")
        self.assertEqual((await self.sam.get("/api/files")).json(), [])
        self.assertEqual(len(self.on_disk(self.alex)), 1)

    async def test_a_file_gone_from_disk_is_file_missing(self):
        file_id = (await self.upload(self.alex, PNG)).json()["file_id"]
        [stored] = self.on_disk(self.alex)
        (storage.account_folder(self.config, self.alex.account_id) / "images" / stored).unlink()
        self.assertRefused(await self.alex.get(f"/api/files/{file_id}"), 404, "file_missing")

    async def test_nothing_is_written_without_a_session(self):
        anonymous = self.browser()
        self.assertRefused(await self.upload(anonymous, PNG), 401, "session_invalid")
        self.assertRefused(await anonymous.get("/api/files"), 401, "session_invalid")


if __name__ == "__main__":
    unittest.main()
