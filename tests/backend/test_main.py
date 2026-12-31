"""Tests of lib/lmcm/__main__.py, which starts LMconman. Needs no database, and
starts no server.

    .venv/bin/python -m unittest discover -s tests/backend -p 'test_main.py'
"""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

import scratch  # noqa: F401
from lmcm import __main__ as start
from test_config import COMPLETE


class StartTest(unittest.TestCase):
    def main(self, config_yml: str):
        """What main() returns, what it wrote to standard error, and the calls
        it made to Uvicorn, with CONFIG_YML as the configuration."""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "config.yml").write_text(config_yml)
            errors = io.StringIO()
            with (mock.patch.dict(os.environ, {"LMCONMAN_CONFIG_DIR": folder}), redirect_stderr(errors),
                  mock.patch.object(start.uvicorn, "run") as run):
                return start.main(), errors.getvalue(), run.call_args_list

    def test_it_listens_where_the_configuration_says(self):
        given = COMPLETE.replace('password: ""', "password: made-up").replace(
            "host: 127.0.0.1\n  port: 8642", "host: 127.0.0.9\n  port: 8655")
        status, errors, calls = self.main(given)
        self.assertEqual((status, errors, len(calls)), (0, "", 1))
        self.assertEqual((calls[0].kwargs["host"], calls[0].kwargs["port"]), ("127.0.0.9", 8655))
        self.assertEqual(calls[0].args[0].state.config.db.password, "made-up")

    def test_a_configuration_that_is_not_complete_is_named_and_nothing_starts(self):
        status, errors, calls = self.main(COMPLETE)
        self.assertEqual((status, calls), (1, []))
        self.assertRegex(errors, r"^lmcm: .*config\.yml: db\.password is not set\n$")


if __name__ == "__main__":
    unittest.main()
