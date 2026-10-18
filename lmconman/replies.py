"""Replies being written, apart from any page: each runs as a task of its own, one at a time
for a conversation, and keeps the server-sent events it has given, which any number of pages
follow, from the first, while it runs. A page that goes away only stops following; a reply
stops when it is told to, and is then stored as stopped by conversations.reply, and so it is
when the application stops.
"""

import asyncio
import json
from collections.abc import AsyncIterator

from lmconman.db import Refused


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


class Running:
    """A reply being written to the message PARENT_ID: the events it has given, and whether it
    has ended."""

    def __init__(self, conversation_id: int, parent_id: int):
        self.conversation_id = conversation_id
        self.parent_id = parent_id
        self.events: list[str] = []
        self.ended = False
        self.task: asyncio.Task | None = None
        self._changed = asyncio.Event()

    def _add(self, event: str) -> None:
        self.events.append(event)
        self._wake()

    def _end(self) -> None:
        self.ended = True
        self._wake()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()

    async def follow(self) -> AsyncIterator[str]:
        """Every event the reply has given and gives, from the first, until it ends."""
        given = 0
        while True:
            if given < len(self.events):
                given += 1
                yield self.events[given - 1]
                continue
            if self.ended:
                return
            await self._changed.wait()


class Replies:
    """The replies being written, by their conversation's id."""

    def __init__(self) -> None:
        self._running: dict[int, Running] = {}

    def running(self, conversation_id: int) -> Running | None:
        return self._running.get(conversation_id)

    def ids(self) -> set[int]:
        """The ids of the conversations whose reply is being written."""
        return set(self._running)

    def refuse_if_running(self, conversation_id: int) -> None:
        """Refuses as reply_running when the conversation's reply is being written."""
        if conversation_id in self._running:
            raise Refused("reply_running")

    def start(self, conversation_id: int, parent_id: int, events: AsyncIterator[str]) -> Running:
        """Runs EVENTS, those of a reply to PARENT_ID, as a task of its own, refusing as
        reply_running when the conversation's reply is already being written. Stopped, it
        gives a last event, "done" with the state "stopped"."""
        self.refuse_if_running(conversation_id)
        running = Running(conversation_id, parent_id)
        self._running[conversation_id] = running

        async def run() -> None:
            try:
                async for event in events:
                    running._add(event)
            except asyncio.CancelledError:
                running._add(_event("done", {"state": "stopped"}))

        running.task = asyncio.create_task(run())
        running.task.add_done_callback(lambda _: self._ended(running))
        return running

    def _ended(self, running: Running) -> None:
        """Forgets RUNNING, however its task ended, cancelled before it began among the ways,
        and ends what its followers follow."""
        if self._running.get(running.conversation_id) is running:
            del self._running[running.conversation_id]
        running._end()

    async def stop(self, conversation_id: int) -> bool:
        """Stops the conversation's reply and waits until it is stored; False when none is
        being written."""
        running = self._running.get(conversation_id)
        if running is None:
            return False
        running.task.cancel()
        await asyncio.wait({running.task})
        return True

    async def stop_all(self) -> None:
        """Stops every reply being written, as the application stops."""
        for conversation_id in list(self._running):
            await self.stop(conversation_id)
