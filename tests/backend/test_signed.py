"""Tests of the signed values that the cookies of signing in through Nextcloud
carry. Needs no database.

    .venv/bin/python -m unittest discover -s tests/backend -p 'test_signed.py'
"""

import time
import types
import unittest
from unittest import mock

import scratch  # noqa: F401
from lmcm import signed

SECRET = "made-up-state-secret"


def at(seconds_ago: float):
    """A stand-in for signed's clock, SECONDS_AGO behind the real one."""
    return mock.patch.object(signed, "time", types.SimpleNamespace(time=lambda: time.time() - seconds_ago))


class SignedTest(unittest.TestCase):
    def test_a_signed_value_comes_back(self):
        value = {"state": "abc", "intent": "sign-in"}
        self.assertEqual(signed.unsign(SECRET, "state", signed.sign(SECRET, "state", value), 600), value)

    def test_another_secret_or_purpose_gets_nothing(self):
        token = signed.sign(SECRET, "state", {"state": "abc"})
        self.assertIsNone(signed.unsign("another-secret", "state", token, 600))
        self.assertIsNone(signed.unsign(SECRET, "verified", token, 600))

    def test_a_changed_value_or_signature_gets_nothing(self):
        token = signed.sign(SECRET, "verified", {"subject": "nc-alex"})
        payload, mac = token.split(".")
        other = signed.sign(SECRET, "verified", {"subject": "nc-root"}).split(".")[0]
        self.assertIsNone(signed.unsign(SECRET, "verified", f"{other}.{mac}", 600))
        flipped = mac[:-1] + ("A" if mac[-1] != "A" else "B")
        self.assertIsNone(signed.unsign(SECRET, "verified", f"{payload}.{flipped}", 600))

    def test_a_value_older_than_its_age_gets_nothing(self):
        with at(601):
            token = signed.sign(SECRET, "state", {"state": "abc"})
        self.assertIsNone(signed.unsign(SECRET, "state", token, 600))
        with at(599):
            token = signed.sign(SECRET, "state", {"state": "abc"})
        self.assertEqual(signed.unsign(SECRET, "state", token, 600), {"state": "abc"})

    def test_a_value_from_further_ahead_than_the_slack_gets_nothing(self):
        with at(-signed.CLOCK_SLACK - 5):
            token = signed.sign(SECRET, "state", "abc")
        self.assertIsNone(signed.unsign(SECRET, "state", token, 600))
        with at(-signed.CLOCK_SLACK + 5):
            token = signed.sign(SECRET, "state", "abc")
        self.assertEqual(signed.unsign(SECRET, "state", token, 600), "abc")

    def test_anything_else_gets_nothing(self):
        def with_mac(data: bytes) -> str:
            payload = signed._encode(data)
            return f"{payload}.{signed._mac(SECRET, 'state', payload)}"

        now = int(time.time())
        for token in (None, "", ".", "a.b.c", "!!.!!", "\u00e9.\u00e9", with_mac(b"not json"), with_mac(b"[1, 2]"),
                      with_mac(b'{"t": %d}' % now), with_mac(b'{"v": 1, "t": "%d"}' % now)):
            self.assertIsNone(signed.unsign(SECRET, "state", token, 600), repr(token))
        self.assertEqual(signed.unsign(SECRET, "state", with_mac(b'{"v": 1, "t": %d}' % now), 600), 1)


if __name__ == "__main__":
    unittest.main()
