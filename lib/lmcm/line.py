"""The backend's own line for each connection: of the requests sent to a
connection with requests at a time set, that many are with its server at once,
and the rest wait, in the order they came.

A request takes a Ticket from the Lines the application keeps, waits for its
turn by going through places(), which gives the number of requests ahead of it
each time that number changes, the ones with the server included, and leaves
the line when it is done, or when it stops waiting. A connection with no
requests at a time set has no line: its tickets have their turn at once.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator


class _Line:
    """One connection's line: the tickets waiting, in order, and how many have
    their turn."""

    def __init__(self) -> None:
        self.waiting: list["Ticket"] = []
        self.running = 0

    def moved(self) -> None:
        """Wakes every waiting ticket, to look at its place again."""
        for ticket in self.waiting:
            ticket.wake.set()


class Ticket:
    """A request's place in a connection's line, which lets LIMIT requests
    through at once, or every request when LIMIT is None."""

    def __init__(self, line: _Line, limit: int | None):
        self.line = line
        self.limit = limit
        self.wake = asyncio.Event()
        self.state = "new"

    def _ahead(self) -> int:
        return self.line.running + self.line.waiting.index(self)

    def _its_turn(self) -> bool:
        return self.line.waiting[0] is self and self.line.running < self.limit

    async def places(self) -> AsyncIterator[int]:
        """Waits for the ticket's turn, giving the number of requests ahead of
        it whenever it changes; gives nothing when its turn comes at once.
        Stopped while it waits, it leaves the line."""
        if self.limit is None:
            self.state = "running"
            return
        self.line.waiting.append(self)
        self.state = "waiting"
        try:
            shown = None
            while not self._its_turn():
                ahead = self._ahead()
                if ahead != shown:
                    shown = ahead
                    yield ahead
                    continue
                self.wake.clear()
                await self.wake.wait()
            self.line.waiting.remove(self)
            self.line.running += 1
            self.state = "running"
            self.line.moved()
        except BaseException:
            self.leave()
            raise

    def leave(self) -> None:
        """Takes the ticket out of the line, whether it waits or has its turn,
        and lets the next one move up."""
        if self.state == "waiting":
            self.line.waiting.remove(self)
        elif self.state == "running" and self.limit is not None:
            self.line.running -= 1
        self.state = "gone"
        self.line.moved()


class Lines:
    """The lines of every connection, by its id."""

    def __init__(self) -> None:
        self._lines: dict[int, _Line] = {}

    def ticket(self, connection_id: int, limit: int | None) -> Ticket:
        """A ticket in the line of CONNECTION_ID, which lets LIMIT requests
        through at once, or every one when LIMIT is None."""
        return Ticket(self._lines.setdefault(connection_id, _Line()), limit)

    @contextlib.asynccontextmanager
    async def turn(self, connection_id: int, limit: int | None) -> AsyncIterator[None]:
        """Waits, without saying its place, for a turn in the line of
        CONNECTION_ID, and leaves the line when the block ends."""
        ticket = self.ticket(connection_id, limit)
        try:
            async for _ in ticket.places():
                pass
            yield
        finally:
            ticket.leave()
