#!/usr/bin/env python3
"""Generate the static update repository under repo/releases/.

LMconman finds a later version by reading three static files, so nothing dynamic is
involved and GitHub Pages serves them:

    index.json                 every release, the latest first, with its notes
    lmconman-0.0.2.tar         the latest one
    lmconman-0.0.2.tar.asc     its signature

    python3 dev/tools/build_repo.py

Only the latest archive is there, since that is the only one `lmcmctl upgrade`
installs, but the index has every release's notes: an installation that skipped some is
shown what each of them brought. All of it comes from HEAD and CHANGELOG.md, and the
archive only with a signature that is good.

The index is not signed. Whoever changed it could hide a release or write other notes,
but could not have another archive installed.

repo/ is emptied first. The website is copied into it afterwards, by `make site`.
"""

import json
import re
import shutil
import subprocess
import sys

import archive
from archive import ROOT, Wrong, releases

REPO = ROOT / "repo"


def notes_of(version: str) -> str:
    """What was written by hand of VERSION in the changelog."""
    ran = subprocess.run([ROOT / "dev" / "scripts" / "changelog-section.sh", version, "--notes"],
                         capture_output=True, text=True)
    if ran.returncode:
        raise Wrong(ran.stderr.strip())
    return ran.stdout.strip()


def index(latest: str) -> dict:
    """LATEST and every release before it. A prerelease is offered to nobody, so its
    section is left out."""
    versions = re.findall(r"^## \[([^\]]+)\]", archive.at_head("CHANGELOG.md"), re.M)
    offered = sorted((v for v in versions if "-" not in v and releases.order(v) <= releases.order(latest)),
                     key=releases.order, reverse=True)
    return {"releases": [{"version": v, "notes": notes_of(v)} for v in offered]}


def main() -> int:
    try:
        version = archive.version()
        if "-" in version:
            raise Wrong(f"{version} is a prerelease, which the repository never offers")
        made = archive.check()
        listed = index(version)
    except Wrong as e:
        print(f"build_repo.py: {e}", file=sys.stderr)
        return 1
    shutil.rmtree(REPO, ignore_errors=True)
    out = REPO / "releases"
    out.mkdir(parents=True)
    shutil.copy(made, out)
    shutil.copy(archive.signature(), out)
    (out / releases.INDEX).write_text(json.dumps(listed, indent=1) + "\n")
    print(f"  ok  {out.relative_to(ROOT)}/ offers {version}, with the notes of {len(listed['releases'])} releases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
