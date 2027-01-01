"""LMconman's version, from the file VERSION, and the check that its database
has every migration this version brings, the files in db/migrations/."""

from pathlib import Path

import psycopg

from lmcm.db import call

ROOT = Path(__file__).resolve().parent.parent.parent
MIGRATIONS = ROOT / "db" / "migrations"


class DatabaseBehind(Exception):
    """The database lacks migrations, which the message names, with the
    command that applies them."""


def version() -> str:
    """This LMconman's version, such as 0.0.1."""
    return (ROOT / "VERSION").read_text().strip()


async def compare(conn: psycopg.AsyncConnection) -> tuple[list[str], list[str]]:
    """The migrations this version brings that the database CONN reaches lacks,
    and those it has that this version does not know. A database made before
    migrations were recorded has none."""
    known = {file.stem for file in MIGRATIONS.glob("*.sql")}
    try:
        applied = {row["version"] for row in await call(conn, "applied_migrations")}
    except psycopg.errors.UndefinedFunction:
        applied = set()
    return sorted(known - applied), sorted(applied - known)


async def check_migrations(conn: psycopg.AsyncConnection) -> None:
    """Raises DatabaseBehind when the database CONN reaches lacks a migration."""
    missing, _ = await compare(conn)
    if missing:
        raise DatabaseBehind(f"the database lacks what version {', '.join(missing)} changed in it; "
                             f"stop LMconman and run {ROOT}/lmcmctl db migrate")
