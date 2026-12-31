"""Tests of the replies being written, apart from any page, alone, in the
test's own process; their use by the application is tested in test_chat.py.

    .venv/bin/python -m unittest discover -s tests/backend -p 'test_replies.py'
"""

import asyncio
import unittest

import scratch  # noqa: F401
from lmcm import replies
from lmcm.db import Refused


async def given(*events: str, gate: asyncio.Event | None = None):
    """EVENTS, then, when GATE is given, a wait until it is set."""
    for event in events:
        yield event
    if gate is not None:
        await gate.wait()


class RepliesTest(unittest.IsolatedAsyncioTestCase):
    async def test_followers_get_every_event_from_the_first_however_late_they_come(self):
        gate = asyncio.Event()
        written = replies.Replies()
        running = written.start(1, 10, given("a", "b", gate=gate))
        early = []
        async with asyncio.timeout(1):
            async for event in running.follow():
                early.append(event)
                if len(early) == 2:
                    break
        self.assertFalse(running.ended)
        gate.set()
        late = [event async for event in running.follow()]
        self.assertEqual((early, late), (["a", "b"], ["a", "b"]))
        self.assertEqual((written.ids(), running.ended), (set(), True))

    async def test_one_at_a_time_for_a_conversation(self):
        gate = asyncio.Event()
        written = replies.Replies()
        written.start(1, 10, given(gate=gate))
        with self.assertRaises(Refused) as refused:
            written.start(1, 11, given())
        self.assertEqual(refused.exception.key, "reply_running")
        written.start(2, 20, given(gate=gate))
        self.assertEqual(written.ids(), {1, 2})
        gate.set()

    async def test_a_reply_stopped_gives_done_stopped_last(self):
        written = replies.Replies()
        running = written.start(1, 10, given("a", gate=asyncio.Event()))
        await asyncio.sleep(0)
        self.assertTrue(await written.stop(1))
        self.assertEqual([event async for event in running.follow()],
                         ["a", replies._event("done", {"state": "stopped"})])
        self.assertFalse(await written.stop(1))

    async def test_a_reply_stopped_before_its_task_began_is_forgotten_and_ends_its_followers(self):
        written = replies.Replies()
        running = written.start(1, 10, given("a"))
        self.assertTrue(await written.stop(1))
        async with asyncio.timeout(1):
            self.assertEqual([event async for event in running.follow()], [])
        self.assertEqual(written.ids(), set())


if __name__ == "__main__":
    unittest.main()
