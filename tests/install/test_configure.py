"""Tests of install/configure.py, which writes the installed configuration, on
temporary folders, as the user running them. Needs no database.

    .venv/bin/python tests/install/test_configure.py
"""

import getpass
import grp
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from lmcm import config  # noqa: E402

HARD = """it's "hard" \\n $HOME `x` # : {a} \u00e9 """
ANSWERS = {
    "PUBLIC_URL": "https://lmconman.example.lan", "DB_HOST": "127.0.0.1", "DB_PORT": "5433", "DB_NAME": "a_db",
    "DB_ADMINUSER": "an_admin", "DB_ADMINPW": HARD + "1", "DB_USER": "an_app", "DB_PASSWORD": HARD + "2",
    "STATE_SECRET": HARD + "3", "CONNECTION_KEY": HARD + "4", "STORAGE_PATH": "/srv/files", "BACKUP_PATH": "/srv/dumps",
    "PACKAGES": "pypi", "NEXTCLOUD_LOGIN": "no", "NEXTCLOUD_URL": "", "NEXTCLOUD_CLIENT_ID": "", "NEXTCLOUD_CLIENT_SECRET": "",
}


class ConfigureTest(unittest.TestCase):
    def written(self, **changed) -> Path:
        """The folder configure.py wrote from ANSWERS with CHANGED."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        done = subprocess.run(
            [sys.executable, "-I", str(ROOT / "install" / "configure.py"), temporary.name, getpass.getuser(),
             grp.getgrgid(os.getgid()).gr_name],
            env={"PATH": os.environ["PATH"], **{f"INSTALL_{k}": v for k, v in (ANSWERS | changed).items()}},
            capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        return Path(temporary.name)

    def test_every_answer_is_read_back_as_given(self):
        folder = self.written()
        loaded, raw = config.load(folder), config.load_raw(folder)
        self.assertEqual((loaded.server.public_url, loaded.server.host, loaded.server.port),
                         ("https://lmconman.example.lan", "127.0.0.1", 8642))
        self.assertEqual((loaded.db.host, loaded.db.port, loaded.db.dbname, loaded.db.user, loaded.db.password),
                         ("127.0.0.1", 5433, "a_db", "an_app", HARD + "2"))
        self.assertEqual((raw["auth"]["state_secret"], loaded.encryption_key), (HARD + "3", HARD + "4"))
        self.assertEqual((str(loaded.storage.root_path), raw["db"]["backup_path"]), ("/srv/files", "/srv/dumps"))
        self.assertEqual(raw["owner"], {"user": "an_admin", "password": HARD + "1"})
        self.assertTrue(loaded.auth.cookie_secure)
        self.assertIsNone(loaded.nextcloud)

    def test_the_owner_is_in_env_alone_and_each_file_has_its_permissions(self):
        folder = self.written(DB_ADMINPW="owner-password")
        self.assertNotIn("owner-password", (folder / "config.yml").read_text())
        self.assertNotIn("an_admin", (folder / "config.yml").read_text())
        self.assertEqual({p.name: oct(p.stat().st_mode & 0o777) for p in folder.iterdir()},
                         {"config.yml": "0o640", ".env": "0o600"})

    def test_an_address_without_https_turns_secure_cookies_off(self):
        self.assertFalse(config.load(self.written(PUBLIC_URL="http://lmconman.lan:8080")).auth.cookie_secure)

    def test_nextcloud(self):
        nextcloud = config.load(self.written(NEXTCLOUD_LOGIN="yes", NEXTCLOUD_URL="https://nc.example.lan", NEXTCLOUD_CLIENT_ID="id",
                                             NEXTCLOUD_CLIENT_SECRET="secret")).nextcloud
        self.assertEqual((nextcloud.instance_address, nextcloud.client_id, nextcloud.client_secret, nextcloud.redirect_uri),
                         ("https://nc.example.lan", "id", "secret",
                          "https://lmconman.example.lan/auth/nextcloud/callback"))

    def test_the_comments_stay(self):
        def comments(path: Path) -> list[str]:
            return [line for line in path.read_text().splitlines()
                    if line.lstrip().startswith("#") and "# backup_path:" not in line]

        self.assertEqual(comments(self.written() / "config.yml"), comments(ROOT / "config.yml.template"))


if __name__ == "__main__":
    unittest.main()
