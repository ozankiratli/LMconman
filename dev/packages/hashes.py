"""Writes install/requirements-hashes.txt: every package install/requirements.txt
pins, at the same version, with the SHA-256 of every file PyPI offers for that
version, as PyPI's JSON API lists them. pip then refuses a file whose hash is not
among them, and a package that is not in the file at all.

    .venv/bin/python dev/packages/hashes.py

Run it after every change to install/requirements.txt, and look at the
difference: a hash gone from a version already pinned means a file was removed
from PyPI. A version PyPI has withdrawn, or one it offers no file for, stops it
with nothing written. It asks PyPI once for each package.

All of a version's files are listed, not only the ones for this machine, so that
the file serves any system and Python the packages are built for. A package that
only some Python needs has to be pinned in requirements.txt too, or pip stops
there: Python 3.10 needs exceptiongroup, for anyio, which is not pinned.
"""

import argparse
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PINS = ROOT / "install" / "requirements.txt"
HASHES = ROOT / "install" / "requirements-hashes.txt"

HEADER = """\
# Made by dev/packages/hashes.py from requirements.txt; change that file, not
# this one. The same packages at the same versions, each with the SHA-256 of
# every file PyPI offers for it, so that pip refuses any other file:
#
#   python3 -m venv .venv
#   .venv/bin/pip install --require-hashes -r install/requirements-hashes.txt
"""


def pins(text: str) -> list[tuple[str, str]]:
    """Each requirement of TEXT, a requirements.txt, as its name, with its
    extras, and its version. Any line that is not name==version is refused."""
    found = []
    for line in text.splitlines():
        line = line.partition("#")[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"([A-Za-z0-9._-]+(?:\[[a-z,]+\])?)==([A-Za-z0-9.]+)", line)
        if not match:
            sys.exit(f"{PINS}: not name==version: {line}")
        found.append((match[1], match[2]))
    return found


def hashes(pin: tuple[str, str]) -> list[str]:
    """The SHA-256 of every file PyPI offers for PIN, sorted."""
    name, version = pin
    address = f"https://pypi.org/pypi/{name.partition('[')[0]}/{version}/json"
    with urllib.request.urlopen(address, timeout=30) as answer:
        files = json.load(answer)["urls"]
    if not files:
        sys.exit(f"{name} {version}: PyPI offers no file")
    if any(file["yanked"] for file in files):
        sys.exit(f"{name} {version}: withdrawn from PyPI")
    return sorted(file["digests"]["sha256"] for file in files)


def main() -> None:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    wanted = pins(PINS.read_text())
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(hashes, wanted))
    blocks = [" \\\n".join([f"{name}=={version}", *(f"    --hash=sha256:{each}" for each in listed)]) + "\n"
              for (name, version), listed in zip(wanted, found)]
    HASHES.write_text(HEADER + "\n" + "".join(blocks))
    print(f"{HASHES.relative_to(ROOT)}: {len(wanted)} packages, {sum(map(len, found))} hashes")


if __name__ == "__main__":
    main()
