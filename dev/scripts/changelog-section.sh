#!/usr/bin/env bash
#
# Print one version's section of CHANGELOG.md on stdout.
#
# Usage: dev/scripts/changelog-section.sh <version> [--notes]
#
# The section runs from `## [<version>]` to whichever comes first: the next `## [`
# heading, the reference-link block at the foot of the file, or the end of the file.
# The `---` rule between sections belongs to neither, so it and the blank lines around
# it are trimmed. Everything else is printed as it stands, the `### Commits` list
# included. That is the body of the GitHub release.
#
# With --notes it prints only what was written by hand, without the heading and the
# commit list. That is what `lmcmctl update` shows.
#
# Exits non-zero with nothing on stdout when the version has no section, when nothing is
# written in it, or when it still carries the placeholder bump-version.sh leaves for the
# summary. The same script is the gate on releasing and what writes the release body, so
# the gate cannot pass a section the body would then fail to produce.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
FILE="$ROOT/CHANGELOG.md"
VERSION=${1:-}
NOTES=${2:-}

[[ -n $VERSION && $# -le 2 && ( -z $NOTES || $NOTES == --notes ) ]] ||
  { echo "Usage: $0 <version> [--notes]   (e.g. 0.0.2)" >&2; exit 1; }

# The heading is matched as a literal rather than as a pattern: a version is full of
# dots, and `## [0.0.1]` as a regular expression also matches `## [0a0b1]`. The version
# reaches awk through ENVIRON rather than -v, which processes escape sequences in the
# value it is given.
VERSION="$VERSION" NOTES="$NOTES" awk '
    BEGIN { want = "## [" ENVIRON["VERSION"] "]"; n = 0 }
    !inside && substr($0, 1, length(want)) == want { inside = 1; heading = $0; next }
    inside {
        # The next section, or the reference-link block that closes the file.
        if (substr($0, 1, 4) == "## [") exit
        if ($0 ~ /^\[[0-9][^]]*\]: /) exit
        if ($0 ~ /^_Summary goes here/) unwritten = 1
        if ($0 == "### Commits") commits = 1
        if (!commits && $0 != "" && $0 != "---") written = 1
        if (!commits || ENVIRON["NOTES"] == "") body[n++] = $0
    }
    END {
        if (!inside) exit 3
        if (unwritten) exit 5
        if (!written) exit 4
        # The rule and the blank lines bounding one section from the next belong
        # to neither.
        last = n - 1
        while (last >= 0 && (body[last] == "" || body[last] == "---")) last--
        first = 0
        if (ENVIRON["NOTES"] == "") print heading
        else while (body[first] == "") first++
        for (i = first; i <= last; i++) print body[i]
    }
' "$FILE" || {
    status=$?
    case $status in
        3) echo "changelog-section.sh: CHANGELOG.md has no '## [$VERSION]' section" >&2 ;;
        4) echo "changelog-section.sh: nothing is written in the '## [$VERSION]' section, above its commits" >&2 ;;
        5)
            echo "changelog-section.sh: the '## [$VERSION]' section still holds the" >&2
            echo "  placeholder summary. That section is the release body, so write it" >&2
            echo "  above the '### Commits' heading before tagging." >&2 ;;
    esac
    exit 1
}
