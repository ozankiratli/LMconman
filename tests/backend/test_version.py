"""Tests of lib/lmcm/version.py and of what it does as LMconman starts, against
the database the configuration in LMCONMAN_CONFIG_DIR names, which they rebuild.

    LMCONMAN_CONFIG_DIR=.tmp/scratch/config .venv/bin/python -m unittest discover -s tests/backend -p 'test_version.py'
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

import scratch
from lmcm import config as configuration
from lmcm import version
from lmcm.app import create_app

STRONG = "Correct-Horse-42-Battery!"


def setUpModule():
    scratch.require()


class VersionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch.rebuild()
        self.config = configuration.load()
        self.app = create_app(self.config)

    async def start(self) -> None:
        async with self.app.router.lifespan_context(self.app):
            pass

    def bringing(self, *versions: str) -> None:
        """Has LMconman bring the migrations of VERSIONS."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in versions:
            (Path(folder.name) / f"{name}.sql").touch()
        patcher = mock.patch.object(version, "MIGRATIONS", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_it_starts_with_every_migration_there(self):
        await self.start()
        self.bringing("0.0.2")
        scratch.owner_execute("INSERT INTO migrations (version) VALUES ('0.0.2')")
        await self.start()

    async def test_it_does_not_start_with_one_missing_and_says_what_to_do(self):
        self.bringing("0.0.2", "0.0.3")
        scratch.owner_execute("INSERT INTO migrations (version) VALUES ('0.0.2')")
        with self.assertRaisesRegex(version.DatabaseBehind, r"version 0\.0\.3 changed.*/lmcmctl db migrate"):
            await self.start()

    async def test_a_database_that_never_recorded_any_lacks_them_all(self):
        self.bringing("0.0.2")
        scratch.owner_execute("DROP FUNCTION applied_migrations(); DROP TABLE migrations")
        with self.assertRaises(version.DatabaseBehind):
            await self.start()

    async def test_the_version_is_for_admins(self):
        async def signed_up(username: str) -> httpx.AsyncClient:
            client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                       base_url=self.config.server.public_url)
            self.addAsyncCleanup(client.aclose)
            answer = await client.post("/api/auth/sign-up", json={"username": username, "password": STRONG})
            self.assertEqual(answer.status_code, 200, answer.text)
            return client

        admin, member = await signed_up("alex"), await signed_up("sam")
        self.assertEqual((await admin.get("/api/admin/version")).json(),
                         {"version": (scratch.ROOT / "VERSION").read_text().strip()})
        self.assertEqual((await member.get("/api/admin/version")).json(), {"error": "not_admin"})


if __name__ == "__main__":
    unittest.main()
