"""The commands of lmcmctl, the command-line tool, that ask LMconman's own code or
its database. The script lmcmctl, at the top of LMconman's folder, runs it:

    PYTHONPATH=lib .venv/bin/python -m lmcm.ctl status | accounts | reset-password USERNAME | config
                                                | update | fetch FOLDER

status asks the database as the app role, and the commands on accounts as the
role that owns it, whose password only the user LMconman's files belong to can
read. No setting's value is printed. update and fetch ask LMconman's update
repository, on the project's website.
"""

import argparse
import asyncio
import re
import secrets
import string
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import psycopg
import yaml
from psycopg.rows import dict_row

from lmcm import config as configuration
from lmcm import passwords, releases, version
from lmcm.db import connect

SERVICE = "lmcm.service"

# What a temporary password is made of: no character that looks like another.
READABLE = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


class Failed(Exception):
    """A command that cannot be done; the message says why."""


def service() -> str | None:
    """What systemd says of the service, when it runs LMconman from here."""
    try:
        said = subprocess.run(["systemctl", "show", "-P", "WorkingDirectory", "-P", "ActiveState", SERVICE],
                              capture_output=True, text=True).stdout.splitlines()
    except FileNotFoundError:
        return None
    if len(said) < 2 or str(version.ROOT) not in said:
        return None
    return next(line for line in said if line != str(version.ROOT))


def answers(server: configuration.Server) -> bool:
    """Whether LMconman answers at its address and port."""
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(server.host, server.host)
    host = f"[{host}]" if ":" in host else host
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with direct.open(f"http://{host}:{server.port}/api/health", timeout=5) as answer:
            return answer.status == 200
    except (urllib.error.URLError, OSError):
        return False


async def database(db: configuration.Db) -> tuple[bool, str]:
    """Whether the database is what this version needs, and what it is."""
    try:
        async with connect(db) as conn:
            missing, unknown = await version.compare(conn)
    except psycopg.Error as e:
        return False, "cannot be used: " + str(e).strip().splitlines()[0]
    if unknown:
        return False, f"belongs to a later version: it has {', '.join(unknown)}"
    if missing:
        return False, f"lacks what {', '.join(missing)} changed; stop LMconman and run lmcmctl db migrate"
    return True, "has everything this version needs"


def status() -> int:
    """Prints how LMconman is doing, a line for each part, and gives 1 when
    something is wrong."""
    config = configuration.load()
    print(f"LMconman   {version.version()}, in {version.ROOT}")
    state = service()
    print(f"service    {state or 'not run by systemd from this folder'}")
    up = answers(config.server)
    print(f"address    {'answers' if up else 'does not answer'} on {config.server.host}:{config.server.port}")
    good, said = asyncio.run(database(config.db))
    print(f"database   {config.db.dbname} on {config.db.host}:{config.db.port} {said}")
    previous = version.ROOT / "previous" / "VERSION"
    if previous.exists():
        print(f"previous   {previous.read_text().strip()}, which lmcmctl revert goes back to")
    return 0 if up and good and state in (None, "active") else 1


def update() -> int:
    """Prints the releases after this version, the latest first, with what each
    brings."""
    installed = version.version()
    found = releases.later_than(installed)
    if not found:
        print(f"LMconman {installed} is the latest version.")
        return 0
    print(f"LMconman {found[0].version} is available; {installed} is installed.")
    for release in found:
        lines = release.notes.splitlines() or ["Nothing is said of it."]
        print(f"\nWhat {release.version} brings:")
        print("\n".join(f"  {line}".rstrip() for line in lines))
    print(f"\nTo install it: sudo {version.ROOT}/lmcmctl upgrade")
    return 0


def fetch(folder: str) -> int:
    """Downloads the latest release after this version into FOLDER, checks its
    signature, and prints the folder it is in. Everything else is printed as an
    error is, and nothing is printed for the folder when there is no later one."""
    installed = version.version()
    found = releases.later_than(installed)
    if not found:
        print(f"LMconman {installed} is the latest version.", file=sys.stderr)
        return 0
    print(f"Downloading LMconman {found[0].version} and checking its signature...", file=sys.stderr)
    print(releases.fetch(found[0], Path(folder)))
    return 0


def owner_connection() -> psycopg.Connection:
    """A connection as the role that owns the database, in one transaction."""
    raw = configuration.load_raw()
    values = {name: configuration.setting(raw, dotted) for name, dotted in {
        "host": "db.host", "port": "db.port", "dbname": "db.dbname",
        "user": "owner.user", "password": "owner.password"}.items()}
    for name, dotted in (("user", "owner.user"), ("password", "owner.password")):
        if not values[name]:
            raise Failed(f"{configuration.OWNER[name]} is not set in .env"
                         + configuration.beyond_reach(configuration.config_dir(), dotted))
    return psycopg.connect(**values, row_factory=dict_row)


def accounts() -> int:
    """Prints every account, the oldest first."""
    with owner_connection() as conn:
        rows = conn.execute(
            "SELECT a.username, a.display_name, a.role, a.active, a.must_change_password,"
            " a.password_hash IS NOT NULL AS has_password,"
            " ARRAY(SELECT i.provider FROM identities i WHERE i.account_id = a.account_id ORDER BY 1) AS providers"
            " FROM accounts a ORDER BY a.created_at, a.username").fetchall()
    if not rows:
        print("There are no accounts. The first one made is the administrator's.")
        return 0
    lines = [("USERNAME", "ROLE", "SIGNS IN WITH", "STATE", "NAME")]
    for row in rows:
        ways = (["password"] if row["has_password"] else []) + row["providers"]
        state = "deactivated" if not row["active"] else (
            "must change password" if row["must_change_password"] else "active")
        lines.append((row["username"], row["role"], ", ".join(ways) or "nothing", state, row["display_name"]))
    widths = [max(len(line[i]) for line in lines) for i in range(4)]
    for line in lines:
        print("  ".join([*(text.ljust(width) for text, width in zip(line, widths)), line[4]]))
    return 0


def temporary_password() -> str:
    """A password that meets the rules, four groups of five characters."""
    while True:
        made = "-".join("".join(secrets.choice(READABLE) for _ in range(5)) for _ in range(4))
        if not passwords.rules_unmet(made):
            return made


def reset_password(username: str) -> int:
    """Gives USERNAME a temporary password, to be changed at the next sign-in,
    signs the account out everywhere, and prints the password."""
    password, salt = temporary_password(), passwords.new_salt()
    with owner_connection() as conn:
        row = conn.execute(
            "UPDATE accounts SET password_salt = %s, password_hash = %s, must_change_password = true"
            " WHERE username = %s RETURNING account_id, active",
            (salt, passwords.hash_password(password, salt), username)).fetchone()
        if not row:
            raise Failed(f"there is no account {username}; lmcmctl account list shows them")
        conn.execute("SELECT public._revoke_sessions(%s)", (row["account_id"],))
    print(f"The temporary password of {username}:\n\n    {password}\n\n"
          "It has to be changed at the next sign-in. The account is signed out everywhere.")
    if not row["active"]:
        print("The account is deactivated, so it cannot sign in until an administrator activates it.")
    if not configuration.load().auth.password_login:
        print("Signing in with a password is off: auth.password_login in config.yml.")
    return 0


def known_settings() -> list[str]:
    """Every setting config.yml.template has, as section.key, the ones it has
    commented out too."""
    section, known = "", []
    for line in (version.ROOT / "config.yml.template").read_text().splitlines():
        if heading := re.match(r"([a-z_]+):", line):
            section = heading[1]
        elif setting := re.match(r"  (?:# )?([a-z_]+):(?: |$)", line):
            known.append(f"{section}.{setting[1]}")
    return known


def config() -> int:
    """Prints which settings are set, never their values, and gives 1 when
    LMconman cannot run with them."""
    directory = configuration.config_dir()
    raw = configuration.load_raw(directory)
    known = known_settings()
    print(f"In {directory}:\n")
    for name in known:
        print(f"  {'set      ' if configuration.setting(raw, name) not in (None, '') else 'not set  '}{name}")
    for key, name in configuration.OWNER.items():
        print(f"  {'set      ' if raw['owner'][key] else 'not set  '}{name}, in .env")
    strange = [f"{section}.{key}" for section, values in raw.items() if section != "owner"
               for key in (values if isinstance(values, dict) else {}) if f"{section}.{key}" not in known]
    if strange:
        print(f"\nNot settings of LMconman, and not used: {', '.join(strange)}")
    configuration.load(directory)
    print("\nLMconman can run with it.")
    return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="lmcmctl")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "accounts", "config", "update"):
        commands.add_parser(name)
    commands.add_parser("reset-password").add_argument("username")
    commands.add_parser("fetch").add_argument("folder")
    given = parser.parse_args(arguments)
    try:
        if given.command == "reset-password":
            return reset_password(given.username)
        if given.command == "fetch":
            return fetch(given.folder)
        return {"status": status, "accounts": accounts, "config": config, "update": update}[given.command]()
    except configuration.ConfigError as e:
        cause = e.__cause__
        if isinstance(cause, yaml.YAMLError):
            mark = getattr(cause, "problem_mark", None)
            e = f"config.yml is not valid YAML{f', at line {mark.line + 1}' if mark else ''}"
        print(f"lmcmctl: {e}", file=sys.stderr)
    except releases.Unavailable as e:
        print(f"lmcmctl: {e}.", file=sys.stderr)
    except Failed as e:
        print(f"lmcmctl: {e}", file=sys.stderr)
    except psycopg.Error as e:
        print(f"lmcmctl: the database: {str(e).strip()}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
