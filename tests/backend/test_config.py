"""Tests of lib/lmcm/config.py, on configurations written into temporary
folders. Needs no database.

    .venv/bin/python -m unittest discover -s tests/backend -p 'test_config.py'
"""

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import scratch  # noqa: F401
from lmcm import config

ROOT = Path(__file__).resolve().parent.parent.parent

COMPLETE = """
server:
  host: 127.0.0.1
  port: 8642
  public_url: https://lmconman.example.lan/
db:
  host: 127.0.0.1
  port: 5432
  dbname: test_db
  user: test_app
  password: ""
storage:
  root_path: /srv/lmconman
auth:
  password_login: true
  nextcloud_login: false
  allow_auto_signup: true
  state_secret: ""
  cookie_name: lmconman_session
  cookie_secure: true
  idle_minutes: 43200
  absolute_hours: 2160
nextcloud:
  instance_address: https://nextcloud.example.lan/
  client_id: ""
  client_secret: ""
connections:
  encryption_key: made-up-key
"""


class ConfigTest(unittest.TestCase):
    def empty_folder(self) -> Path:
        """A temporary folder, removed after the test."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def folder(self, config_yml: str, env: str | None = None) -> Path:
        """A temporary configuration folder holding CONFIG_YML, and ENV as its
        .env when given."""
        directory = self.empty_folder()
        (directory / "config.yml").write_text(textwrap.dedent(config_yml))
        if env is not None:
            (directory / ".env").write_text(textwrap.dedent(env))
        return directory

    def test_a_secret_set_in_config_yml_is_used(self):
        directory = self.folder(COMPLETE.replace('password: ""', "password: from-yml"))
        self.assertEqual(config.load(directory).db.password, "from-yml")

    def test_a_secret_left_empty_comes_from_env(self):
        directory = self.folder(COMPLETE, "LMCONMAN_DB_PASSWORD=from-env\n")
        self.assertEqual(config.load(directory).db.password, "from-env")

    def test_a_secret_set_in_config_yml_wins_over_env(self):
        directory = self.folder(COMPLETE.replace('password: ""', "password: from-yml"),
                                "LMCONMAN_DB_PASSWORD=from-env\n")
        self.assertEqual(config.load(directory).db.password, "from-yml")

    def test_env_quotes_comments_and_blank_lines(self):
        directory = self.folder(COMPLETE, """
            # a comment
            LMCONMAN_DB_PASSWORD="quoted value"

            LMCONMAN_DB_ADMINPW='single $quoted'
            """)
        raw = config.load_raw(directory)
        self.assertEqual(config.setting(raw, "db.password"), "quoted value")
        self.assertEqual(config.setting(raw, "owner.password"), "single $quoted")

    def test_the_owner_comes_from_env_alone(self):
        given = COMPLETE.replace('  password: ""\n', '  password: ""\n  adminuser: yml\n  adminpw: yml\n') + (
            "owner:\n  user: yml\n  password: yml\n")
        for env, owner in ((None, {"user": "", "password": ""}),
                           ("LMCONMAN_DB_ADMINPW=pw\n", {"user": "", "password": "pw"}),
                           ("LMCONMAN_DB_ADMINUSER=name\nLMCONMAN_DB_ADMINPW=pw\n", {"user": "name", "password": "pw"})):
            with self.subTest(env):
                self.assertEqual(config.load_raw(self.folder(given, env))["owner"], owner)

    def test_a_line_in_env_that_is_not_key_value(self):
        directory = self.folder(COMPLETE, "LMCONMAN_DB_PASSWORD\n")
        with self.assertRaisesRegex(config.ConfigError, "line 1: not KEY=value"):
            config.load_raw(directory)

    def locked(self, config_yml: str, env: str = "LMCONMAN_DB_ADMINPW=owner\n") -> Path:
        """A folder as folder() makes it, whose .env this user may not read."""
        directory = self.folder(config_yml, env)
        (directory / ".env").chmod(0)
        if os.access(directory / ".env", os.R_OK):
            self.skipTest("this user reads a file with no permissions, as root does")
        return directory

    def test_a_env_out_of_reach_changes_nothing_when_config_yml_has_the_secrets(self):
        full = COMPLETE.replace("nextcloud_login: false", "nextcloud_login: true").replace(
            'password: ""', "password: from-yml").replace('state_secret: ""', "state_secret: s").replace(
            'client_id: ""', "client_id: id").replace('client_secret: ""', "client_secret: secret")
        self.assertEqual(config.load(self.locked(full)), config.load(self.folder(full)))
        self.assertEqual(config.setting(config.load_raw(self.locked(full)), "owner.password"), "")

    def test_a_secret_missing_with_env_out_of_reach_stops_loading_and_says_both(self):
        full = COMPLETE.replace("nextcloud_login: false", "nextcloud_login: true").replace(
            'password: ""', "password: from-yml").replace('state_secret: ""', "state_secret: s").replace(
            'client_id: ""', "client_id: id").replace('client_secret: ""', "client_secret: secret")
        for dotted, line in (("db.password", "password: from-yml"), ("auth.state_secret", "state_secret: s"),
                             ("nextcloud.client_id", "client_id: id"), ("nextcloud.client_secret", "client_secret: secret"),
                             ("connections.encryption_key", "encryption_key: made-up-key")):
            directory = self.locked(full.replace(line, f'{line.split(":")[0]}: ""'))
            with self.subTest(dotted), self.assertRaises(config.ConfigError) as refused:
                config.load(directory)
            self.assertIn(f"{dotted} is not set, and this user may not read {directory / '.env'}", str(refused.exception))
        with self.assertRaises(config.ConfigError) as refused:
            config.load(self.locked(full.replace("  dbname: test_db\n", "")))
        self.assertTrue(str(refused.exception).endswith("db.dbname is not set"), refused.exception)

    def test_as_a_script_it_refuses_a_secret_that_env_out_of_reach_may_hold(self):
        directory = self.locked(COMPLETE.replace('password: ""', "password: from-yml"))
        for asked, status in ((["pw=owner.password"], 1), (["name=owner.user"], 1),
                              (["pw=db.password", "none=db.nothing"], 0)):
            result = subprocess.run([sys.executable, "-I", str(ROOT / "lib" / "lmcm" / "config.py"), *asked],
                                    env={**os.environ, "LMCONMAN_CONFIG_DIR": str(directory)}, capture_output=True, text=True)
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertEqual("may not read" in result.stderr, status == 1, result.stderr)

    def test_the_calling_shell_environment_is_not_read(self):
        directory = self.folder(COMPLETE)
        os.environ["LMCONMAN_DB_PASSWORD"] = "from-shell"
        self.addCleanup(os.environ.pop, "LMCONMAN_DB_PASSWORD")
        with self.assertRaisesRegex(config.ConfigError, "db.password is not set"):
            config.load(directory)

    def test_no_config_yml(self):
        with self.assertRaisesRegex(config.ConfigError, "cannot read"):
            config.load(self.empty_folder())

    def test_config_yml_that_is_not_yaml(self):
        with self.assertRaisesRegex(config.ConfigError, "not valid YAML"):
            config.load(self.folder("db: [unclosed\n"))

    def test_a_setting_missing(self):
        directory = self.folder(COMPLETE.replace("  dbname: test_db\n", ""), "LMCONMAN_DB_PASSWORD=x\n")
        with self.assertRaisesRegex(config.ConfigError, "db.dbname is not set"):
            config.load(directory)

    def test_a_port_that_is_not_a_number(self):
        directory = self.folder(COMPLETE.replace("port: 8642", "port: eighty"), "LMCONMAN_DB_PASSWORD=x\n")
        with self.assertRaisesRegex(config.ConfigError, "server.port must be a whole number"):
            config.load(directory)

    def test_a_switch_that_is_not_true_or_false(self):
        directory = self.folder(COMPLETE.replace("cookie_secure: true", "cookie_secure: maybe"),
                                "LMCONMAN_DB_PASSWORD=x\n")
        with self.assertRaisesRegex(config.ConfigError, "auth.cookie_secure must be true or false"):
            config.load(directory)

    def test_the_upload_limit_has_a_default_and_takes_a_value(self):
        self.assertEqual(config.load(self.folder(COMPLETE, "LMCONMAN_DB_PASSWORD=x\n")).storage.max_upload_mb,
                         config.MAX_UPLOAD_MB)
        directory = self.folder(COMPLETE.replace("  root_path: /srv/lmconman\n",
                                                 "  root_path: /srv/lmconman\n  max_upload_mb: 5\n"),
                                "LMCONMAN_DB_PASSWORD=x\n")
        self.assertEqual(config.load(directory).storage.max_upload_mb, 5)

    def test_an_upload_limit_below_one_is_refused(self):
        directory = self.folder(COMPLETE.replace("  root_path: /srv/lmconman\n",
                                                 "  root_path: /srv/lmconman\n  max_upload_mb: 0\n"),
                                "LMCONMAN_DB_PASSWORD=x\n")
        with self.assertRaisesRegex(config.ConfigError, "storage.max_upload_mb must be at least 1"):
            config.load(directory)

    def test_with_both_ways_of_signing_in_off_password_sign_in_is_on(self):
        directory = self.folder(COMPLETE.replace("password_login: true", "password_login: false"),
                                "LMCONMAN_DB_PASSWORD=x\n")
        self.assertTrue(config.load(directory).auth.password_login)

    def test_nextcloud_settings_are_not_needed_while_its_sign_in_is_off(self):
        loaded = config.load(self.folder(COMPLETE, "LMCONMAN_DB_PASSWORD=x\n"))
        self.assertIsNone(loaded.nextcloud)

    def test_nextcloud_sign_in_needs_its_client_id(self):
        directory = self.folder(COMPLETE.replace("nextcloud_login: false", "nextcloud_login: true"),
                                "LMCONMAN_DB_PASSWORD=x\nLMCONMAN_STATE_SECRET=s\n")
        with self.assertRaisesRegex(config.ConfigError, "nextcloud.client_id is not set"):
            config.load(directory)

    def test_nextcloud_addresses_are_made_from_the_instance_and_public_url(self):
        directory = self.folder(COMPLETE.replace("nextcloud_login: false", "nextcloud_login: true"), """
            LMCONMAN_DB_PASSWORD=x
            LMCONMAN_STATE_SECRET=s
            LMCONMAN_NEXTCLOUD_CLIENT_ID=id
            LMCONMAN_NEXTCLOUD_CLIENT_SECRET=secret
            """)
        nextcloud = config.load(directory).nextcloud
        self.assertEqual(nextcloud.authorize_url, "https://nextcloud.example.lan/apps/oauth2/authorize")
        self.assertEqual(nextcloud.token_url, "https://nextcloud.example.lan/apps/oauth2/api/v1/token")
        self.assertEqual(nextcloud.profile_url,
                         "https://nextcloud.example.lan/ocs/v2.php/cloud/user?format=json")
        self.assertEqual(nextcloud.redirect_uri, "https://lmconman.example.lan/auth/nextcloud/callback")

    def test_a_nextcloud_address_given_wins(self):
        changed = COMPLETE.replace("nextcloud_login: false", "nextcloud_login: true").replace(
            "  client_id: \"\"\n",
            "  client_id: id\n  token_url: https://nc-internal.example.lan/index.php/apps/oauth2/api/v1/token\n")
        directory = self.folder(changed, "LMCONMAN_DB_PASSWORD=x\nLMCONMAN_STATE_SECRET=s\n"
                                         "LMCONMAN_NEXTCLOUD_CLIENT_SECRET=secret\n")
        self.assertEqual(config.load(directory).nextcloud.token_url,
                         "https://nc-internal.example.lan/index.php/apps/oauth2/api/v1/token")

    def test_the_templates_filled_in_load(self):
        filled = (ROOT / "config.yml.template").read_text().replace('  password: ""', "  password: made-up").replace(
            '  encryption_key: ""', "  encryption_key: made-up")
        directory = self.folder(filled, (ROOT / ".env.template").read_text())
        loaded = config.load(directory)
        self.assertEqual((loaded.server.port, loaded.db.dbname, loaded.db.user), (8642, "lmcm_db", "lmcm_db_app"))
        self.assertEqual(config.load_raw(directory)["owner"], {"user": "lmcm_db_admin", "password": ""})
        self.assertEqual(set(config.read_env_file(directory / ".env")), set(config.OWNER.values()))

    def test_as_a_script_it_prints_shell_assignments(self):
        directory = self.folder(COMPLETE, "LMCONMAN_DB_ADMINPW=it's $here\n")
        result = subprocess.run(
            [sys.executable, "-I", str(ROOT / "lib" / "lmcm" / "config.py"),
             "name=db.dbname", "pw=owner.password", "signup=auth.allow_auto_signup", "none=db.nothing"],
            env={**os.environ, "LMCONMAN_CONFIG_DIR": str(directory)},
            capture_output=True, text=True, check=True,
        )
        shell = subprocess.run(["bash", "-c", result.stdout + 'printf "%s|%s|%s|%s" "$name" "$pw" "$signup" "$none"'],
                               capture_output=True, text=True, check=True)
        self.assertEqual(shell.stdout, "test_db|it's $here|true|")


if __name__ == "__main__":
    unittest.main()
