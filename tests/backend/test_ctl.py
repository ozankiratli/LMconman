"""Tests lmcm.ctl, the commands of lmcmctl that ask LMconman's own code or its
database, against the database the configuration in LMCONMAN_CONFIG_DIR names."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scratch

from lmcm import ctl, passwords


def ran(*arguments: str) -> tuple[int, str, str]:
    """What a command gives, prints, and prints as an error."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = ctl.main(list(arguments))
    return status, out.getvalue(), err.getvalue()


class AccountsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch.require()
        scratch.rebuild()

    def test_with_no_accounts_it_says_who_the_first_will_be(self):
        scratch.owner_execute("DELETE FROM accounts")
        self.assertIn("The first one made is the administrator's", ran("accounts")[1])

    def test_a_reset_password_signs_in_once_and_ends_every_session(self):
        scratch.owner_execute("DELETE FROM accounts")
        scratch.owner_execute(
            "INSERT INTO accounts (account_id, username, display_name, password_salt, password_hash, role)"
            " VALUES ('ctltest1', 'alex', 'Alex', 'made-up', '\\x00', 'admin')")
        scratch.owner_execute(
            "SELECT _start_session('ctltest1', sha256('made-up'), interval '1 hour', interval '1 hour')")
        self.assertEqual(scratch.owner_query("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")[0][0], 1)
        status, out, _ = ran("accounts")
        self.assertEqual(status, 0)
        self.assertRegex(out, r"alex +admin +password +active +Alex")

        status, out, _ = ran("reset-password", "alex")
        self.assertEqual(status, 0)
        password = out.split("\n\n")[1].strip()
        self.assertEqual(passwords.rules_unmet(password), [])
        row = scratch.owner_query("SELECT password_salt, password_hash, must_change_password FROM accounts")[0]
        self.assertEqual(bytes(row[1]), passwords.hash_password(password, row[0]))
        self.assertTrue(row[2])
        self.assertEqual(scratch.owner_query("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")[0][0], 0)
        self.assertRegex(ran("accounts")[1], r"must change password")

    def test_an_unknown_account_changes_nothing(self):
        status, _, err = ran("reset-password", "nobody")
        self.assertEqual(status, 1)
        self.assertIn("there is no account nobody", err)

    def test_the_status_says_what_the_database_lacks_and_does_not_know(self):
        self.assertIn("has everything this version needs", ran("status")[1])
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "99.0.0.sql").write_text("")
            with mock.patch.object(ctl.version, "MIGRATIONS", Path(folder)):
                status, out, _ = ran("status")
        self.assertEqual(status, 1)
        self.assertIn("lacks what 99.0.0 changed; stop LMconman and run lmcmctl db migrate", out)
        scratch.owner_execute("INSERT INTO migrations (version) VALUES ('98.0.0')")
        try:
            status, out, _ = ran("status")
        finally:
            scratch.owner_execute("DELETE FROM migrations WHERE version = '98.0.0'")
        self.assertEqual(status, 1)
        self.assertIn("belongs to a later version: it has 98.0.0", out)


class ConfigTest(unittest.TestCase):
    """The configuration's check, with made-up configurations."""

    def check(self, text: str, env: str = "") -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "config.yml").write_text(text)
            (Path(folder) / ".env").write_text(env)
            with mock.patch.dict(os.environ, {"LMCONMAN_CONFIG_DIR": folder}):
                return ran("config")

    def test_it_knows_every_setting_of_the_template(self):
        known = ctl.known_settings()
        for name in ("server.public_url", "db.backup_path", "storage.max_upload_mb", "nextcloud.token_url"):
            self.assertIn(name, known)
        self.assertEqual(len(known), len(set(known)))

    def test_it_says_what_is_missing_and_what_it_does_not_know_and_no_value(self):
        status, out, err = self.check("db:\n  password: made-up-secret\n  pasword: other-secret\n",
                                      "LMCONMAN_DB_ADMINPW=owner-secret\n")
        self.assertEqual(status, 1)
        self.assertRegex(out, r"(?m)^  set +db\.password$")
        self.assertRegex(out, r"(?m)^  not set +db\.host$")
        self.assertRegex(out, r"(?m)^  set +LMCONMAN_DB_ADMINPW, in \.env$")
        self.assertIn("not used: db.pasword", out)
        self.assertIn("server.public_url is not set", err)
        self.assertNotIn("-secret", out + err)

    def test_a_file_that_is_not_yaml_is_named_by_its_line_alone(self):
        status, out, err = self.check("db:\n  password: \"made-up-secret\n  user: [\n")
        self.assertEqual(status, 1)
        self.assertIn("config.yml is not valid YAML, at line", err)
        self.assertNotIn("made-up-secret", out + err)


class PasswordTest(unittest.TestCase):
    def test_temporary_passwords_meet_the_rules_and_differ(self):
        made = {ctl.temporary_password() for _ in range(200)}
        self.assertEqual(len(made), 200)
        self.assertEqual([p for p in made if passwords.rules_unmet(p)], [])
        self.assertFalse(set("".join(made)) & set("0O1lI"))


if __name__ == "__main__":
    unittest.main()
