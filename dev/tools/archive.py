#!/usr/bin/env python3
"""Build LMconman's release archive from HEAD, sign it, and check the signature.

    python3 dev/tools/archive.py build     dist/lmconman-0.0.2.tar
    python3 dev/tools/archive.py sign      the same, and dev/signatures/lmconman-0.0.2.tar.asc
    python3 dev/tools/archive.py check     build it again and hold it against that signature

The archive has one folder, lmconman-0.0.2, with everything install/program.txt names
and install.config.template. Signing happens on the developer's machine, before the
tag: the key is never on GitHub. What travels is the signature alone, committed with
the version, and the workflow builds the archive again from the tag. For that to work
the same files have to give the same bytes on both machines, and three things see to
it: the files are taken from git's tree rather than from a commit, whose id would
otherwise be written into the archive; they are all dated by the day in the
changelog's heading; and the archive is not compressed, since two machines'
compressors need not agree.

Nothing outside that list changes the archive, so the commit that adds the signature,
and any later one that leaves LMconman's own files alone, keeps it valid.

Needs git, and GnuPG to sign.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "lib"))
sys.dont_write_bytecode = True

from lmcm import releases  # noqa: E402

DIST = ROOT / "dist"
SIGNATURES = ROOT / "dev" / "signatures"
KEY = ROOT / "install" / "release-key.gpg"
LIST = "install/program.txt"
BESIDES = ["install.config.template"]


class Wrong(Exception):
    """Something that stops a release; the message says what."""


def run(*command: str) -> bytes:
    try:
        ran = subprocess.run(command, capture_output=True, cwd=ROOT)
    except FileNotFoundError:
        raise Wrong(f"the command {command[0]} is missing") from None
    if ran.returncode:
        raise Wrong(f"{command[0]} failed: {ran.stderr.decode(errors='replace').strip()}")
    return ran.stdout


def at_head(path: str) -> str:
    return run("git", "show", f"HEAD:{path}").decode()


def version() -> str:
    return at_head("VERSION").strip()


def entries() -> list[str]:
    return at_head(LIST).split() + BESIDES


def day(name: str) -> str:
    """The day in the heading of the version's section of the changelog."""
    found = re.search(rf"^## \[{re.escape(name)}\] - (\d{{4}}-\d\d-\d\d)$", at_head("CHANGELOG.md"), re.M)
    if not found:
        raise Wrong(f"CHANGELOG.md has no heading such as '## [{name}] - 2027-01-01'")
    return found[1]


def build() -> Path:
    """Writes the archive of HEAD into dist/."""
    name = version()
    if not releases.VERSION.fullmatch(name):
        raise Wrong(f"VERSION says {name!r}, which is not a version")
    archive = DIST / releases.archive_of(name)
    DIST.mkdir(exist_ok=True)
    archive.write_bytes(run(
        "git", "-c", "tar.umask=0022", "archive", "--format=tar", f"--mtime={day(name)} 00:00:00 +0000",
        f"--prefix={releases.folder_of(name)}/", "HEAD^{tree}", "--", *entries()))
    return archive


def signature() -> Path:
    return SIGNATURES / releases.signature_of(version())


def check() -> Path:
    """Builds the archive, and raises Wrong unless the signature is of it."""
    archive = build()
    if not signature().exists():
        raise Wrong(f"{signature().relative_to(ROOT)} is not there: make sign, and commit it")
    try:
        releases.check_signature(archive, signature(), KEY)
    except releases.Unavailable as e:
        raise Wrong(f"{signature().relative_to(ROOT)} is not good for what HEAD holds ({e}). "
                    "If anything changed after it was signed, test and sign again") from e
    return archive


def fingerprint() -> str:
    """The fingerprint of the first key in install/release-key.gpg, the one that signs."""
    if not KEY.exists():
        raise Wrong("install/release-key.gpg is not there: see 'Once, before the first release' in dev/RELEASING.md")
    for line in run("gpg", "--batch", "--show-keys", "--with-colons", str(KEY)).decode().splitlines():
        if line.startswith("fpr:"):
            return line.split(":")[9]
    raise Wrong("install/release-key.gpg holds no key")


def sign() -> Path:
    """Signs the archive of HEAD. The tests ran on the files in the working tree, so
    those have to be the ones HEAD holds."""
    changed = run("git", "status", "--porcelain", "--", *entries()).decode().strip()
    if changed:
        raise Wrong(f"these are not committed, and the archive is made from what is:\n{changed}")
    key, archive = fingerprint(), build()
    SIGNATURES.mkdir(exist_ok=True)
    signature().unlink(missing_ok=True)
    # Not captured: gpg asks for the passphrase.
    if subprocess.run(["gpg", "--local-user", f"{key}!", "--armor", "--detach-sign",
                       "--output", str(signature()), str(archive)]).returncode:
        raise Wrong("gpg did not sign it")
    check()
    return signature()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build", "sign", "check"])
    command = parser.parse_args().command
    try:
        made = {"build": build, "sign": sign, "check": check}[command]()
    except Wrong as e:
        print(f"archive.py: {e}", file=sys.stderr)
        return 1
    said = "is signed by the project's key" if command == "check" else "is written"
    print(f"  ok  {made.relative_to(ROOT)} {said}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
