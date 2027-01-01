"""LMconman's update repository: which releases are later than the one installed,
and getting the latest, whose signature is checked before it is opened. The names
of a release's files are made here, for dev/tools/ too, which imports this with
Python's standard library alone.

The repository is a folder of the project's website: an index of the releases, with
what each brings, the latest one's archive, whose one folder holds LMconman, and
the archive's signature by the project's key, whose public half is
install/release-key.gpg. Nothing is said of this LMconman when it is asked."""

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = "https://ozankiratli.github.io/LMconman/releases"
INDEX = "index.json"
KEY = Path(__file__).resolve().parent.parent.parent / "install" / "release-key.gpg"
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([a-z]+)(\d+))?")
LARGEST = 50 * 1024 * 1024


class Unavailable(Exception):
    """A release that cannot be found, had or trusted; the message says why."""


@dataclass
class Release:
    version: str
    notes: str


def order(version: str) -> tuple:
    """A key that sorts versions, a prerelease before its release."""
    found = VERSION.fullmatch(version)
    if not found:
        raise ValueError(f"{version!r} is not a version such as 0.0.2 or 0.0.2-beta1")
    *numbers, word, count = found.groups()
    return (*map(int, numbers), word is None, word or "", int(count or 0))


def folder_of(version: str) -> str:
    """The one folder in a version's archive."""
    return f"lmconman-{version}"


def archive_of(version: str) -> str:
    return f"{folder_of(version)}.tar"


def signature_of(version: str) -> str:
    return f"{archive_of(version)}.asc"


def readable(text: str) -> str:
    """TEXT without any character that is not for reading."""
    return "".join(c for c in text if c == "\n" or c.isprintable()).strip()


def _get(name: str) -> bytes:
    """The file NAME of the repository."""
    import httpx

    headers = {"User-Agent": "LMconman", "Accept-Encoding": "identity"}
    address = f"{REPOSITORY}/{name}"
    try:
        with httpx.stream("GET", address, headers=headers, follow_redirects=True, timeout=30) as answer:
            if answer.status_code == 404:
                raise Unavailable(f"{answer.url.host} has no {name}")
            if answer.status_code != 200:
                raise Unavailable(f"{answer.url.host} answered {answer.status_code}")
            got = bytearray()
            for piece in answer.iter_raw():
                got += piece
                if len(got) > LARGEST:
                    raise Unavailable(f"{answer.url.host} sent more than a release can be")
            return bytes(got)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise Unavailable(f"{httpx.URL(REPOSITORY).host} cannot be reached: {e or type(e).__name__}") from e


def later_than(current: str) -> list[Release]:
    """The releases after the version CURRENT, the latest first."""
    try:
        listed = [Release(entry["version"], readable(entry["notes"])) for entry in json.loads(_get(INDEX))["releases"]]
        found = [release for release in listed if order(release.version) > order(current)]
    except (ValueError, KeyError, TypeError) as e:
        raise Unavailable("the list of releases is not as expected") from e
    return sorted(found, key=lambda release: order(release.version), reverse=True)


def check_signature(archive: Path, signature: Path, key: Path = KEY) -> None:
    """Raises Unavailable unless SIGNATURE is one of ARCHIVE by a key in KEY that
    is still good."""
    if not key.exists():
        raise Unavailable(f"{key} is not there, so no release can be checked")
    try:
        ran = subprocess.run(["gpgv", "--status-fd", "1", "--keyring", str(key), str(signature), str(archive)],
                             capture_output=True, text=True, errors="replace")
    except FileNotFoundError:
        raise Unavailable("the command gpgv is missing, which checks a release's signature "
                          "(on Debian: sudo apt install gpgv)") from None
    good = any(line.startswith("[GNUPG:] GOODSIG ") for line in ran.stdout.splitlines())
    if ran.returncode or not good:
        raise Unavailable(f"{archive.name} is not signed by LMconman's key, or was changed since. It was not opened")


def fetch(release: Release, folder: Path) -> Path:
    """Downloads RELEASE, the latest, into FOLDER, checks its signature, opens it,
    and returns the folder LMconman is in."""
    names = archive_of(release.version), signature_of(release.version)
    for name in names:
        (folder / name).write_bytes(_get(name))
    check_signature(folder / names[0], folder / names[1])
    ran = subprocess.run(["tar", "-C", str(folder), "--no-same-owner", "-xf", str(folder / names[0])],
                         capture_output=True, text=True)
    if ran.returncode:
        raise Unavailable(f"{names[0]} cannot be opened: {ran.stderr.strip()}")
    opened = folder / folder_of(release.version)
    named = opened / "VERSION"
    if not named.is_file() or named.read_text().strip() != release.version:
        raise Unavailable(f"{names[0]} does not hold LMconman {release.version}")
    return opened
