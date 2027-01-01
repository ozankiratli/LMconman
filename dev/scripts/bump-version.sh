#!/usr/bin/env bash
#
# Set LMconman's version and open a CHANGELOG section for it.
#
#     dev/scripts/bump-version.sh 0.0.2
#     dev/scripts/bump-version.sh 0.0.2 --dry-run
#
# Changes VERSION, which is the only place the version is written down, and prepends a
# CHANGELOG section listing every commit since the last tag under a "### Commits"
# heading, with the matching reference-link definition at the foot of the file.
#
# Write this version's notes ABOVE the "### Commits" heading, not over it: the commit
# list stays in the changelog as the record of what actually landed, and the whole
# section becomes the body of the GitHub release.
#
# Run again for a version that is open and not tagged yet, it brings the commit list and
# the day in the heading up to date, and leaves the notes alone.
#
# Does not commit, sign, tag or push. dev/RELEASING.md has those steps.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
CHANGELOG="$ROOT/CHANGELOG.md"

VERSION=${1:-}
DRY_RUN=${2:-}

die() { echo "bump-version.sh: $*" >&2; exit 1; }

[[ $# -le 2 && ( -z $DRY_RUN || $DRY_RUN == --dry-run ) && $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-z]+[0-9]+)?$ ]] ||
  die "give a version: bump-version.sh <version> [--dry-run]
  release:     0.0.2        tagged v0.0.2
  prerelease:  0.0.2-beta1  tagged p0.0.2-beta1"

for f in "$ROOT/VERSION" "$CHANGELOG"; do
  [ -f "$f" ] || die "$f not found"
done

# A prerelease has a tag of its own shape, which prerelease.yml answers to and
# release.yml does not.
if [[ $VERSION == *-* ]]; then
  TAG="p$VERSION"
  KIND="prerelease (offered to nobody)"
else
  TAG="v$VERSION"
  KIND="release (offered to every installation)"
fi

CURRENT=$(cat "$ROOT/VERSION")
# '~' is the one character sort -V puts before nothing at all, so that 0.0.2-beta1
# comes before 0.0.2.
NEWEST=$(printf '%s\n' "${CURRENT/-/\~}" "${VERSION/-/\~}" | sort -V | tail -1)
[ "$NEWEST" = "${VERSION/-/\~}" ] || die "$VERSION is before $CURRENT, the version in VERSION"
[ -z "$(git -C "$ROOT" tag --list "v$VERSION" "p$VERSION" "$VERSION-pre")" ] || die "$VERSION is tagged already"

LAST_TAG=$(git -C "$ROOT" describe --tags --abbrev=0 2>/dev/null || true)
if [ -n "$LAST_TAG" ]; then
  RANGE="$LAST_TAG..HEAD"
  SINCE="since $LAST_TAG"
else
  RANGE="HEAD"
  SINCE="from the beginning of the repository"
fi

# --no-merges: a merge commit says nothing a reader wants in a changelog, and the
# commits it brought in are listed on their own. --reverse: oldest first, so the list
# reads in the order the work happened.
COMMITS=$(git -C "$ROOT" log --no-merges --reverse --abbrev=7 --format='- (%h) %s' "$RANGE")
[ -n "$COMMITS" ] || die "no commits $SINCE - nothing to release"
COUNT=$(printf '%s\n' "$COMMITS" | wc -l)

# Every `## [x.y.z]` heading is a Markdown reference link and renders as literal
# brackets without a definition.
LINK="[$VERSION]: https://github.com/ozankiratli/LMconman/releases/tag/$TAG"

ENTRY="## [$VERSION] - $(date +%F)

_Summary goes here. It becomes the body of the GitHub release._

### Commits

$COMMITS

---
"

echo "version:   $CURRENT -> $VERSION"
echo "tag:       $TAG    $KIND"
echo "commits:   $COUNT $SINCE"

OPEN=
if grep -qF "## [$VERSION]" "$CHANGELOG"; then OPEN=1; fi

if [ -n "$DRY_RUN" ]; then
  echo
  if [ -n "$OPEN" ]; then
    echo "--- the commits in this version's section would become ---"
    printf '%s\n' "$COMMITS"
  else
    echo "--- CHANGELOG.md would gain ---"
    printf '%s\n%s\n' "$ENTRY" "$LINK"
  fi
  exit 0
fi

# The texts reach awk through ENVIRON rather than -v, because -v processes escape
# sequences and would rewrite a commit subject that happens to contain \t or \n.
if [ -n "$OPEN" ]; then
  WANT="## [$VERSION]" TODAY=$(date +%F) COMMITS="$COMMITS" awk '
      substr($0, 1, 4) == "## [" { inside = substr($0, 1, length(ENVIRON["WANT"])) == ENVIRON["WANT"]; listing = 0 }
      inside && substr($0, 1, 4) == "## [" { print ENVIRON["WANT"] " - " ENVIRON["TODAY"]; next }
      inside && $0 == "### Commits" { print; print ""; print ENVIRON["COMMITS"]; print ""; listing = 1; next }
      listing && ($0 == "---" || $0 ~ /^\[[0-9][^]]*\]: /) { listing = 0 }
      !listing { print }
  ' "$CHANGELOG" > "$CHANGELOG.tmp"
else
  # Above the newest existing section, or above the link definitions when there is none.
  ENTRY="$ENTRY" awk '
      !inserted && (/^## \[/ || /^\[[0-9][^]]*\]: /) { print ENVIRON["ENTRY"]; inserted = 1 }
      { print }
      END { if (!inserted) print ENVIRON["ENTRY"] }
  ' "$CHANGELOG" > "$CHANGELOG.tmp"
fi
mv "$CHANGELOG.tmp" "$CHANGELOG"

if ! grep -qF "[$VERSION]: " "$CHANGELOG"; then
  # Above the newest existing definition, keeping the list in descending order.
  LINK="$LINK" awk '
      !inserted && /^\[[0-9][^]]*\]: / { print ENVIRON["LINK"]; inserted = 1 }
      { print }
      END { if (!inserted) print ENVIRON["LINK"] }
  ' "$CHANGELOG" > "$CHANGELOG.tmp"
  mv "$CHANGELOG.tmp" "$CHANGELOG"
fi
printf '%s\n' "$VERSION" > "$ROOT/VERSION"

echo
echo "VERSION and CHANGELOG.md updated. Next, by hand: this version's notes in"
echo "CHANGELOG.md, above its '### Commits' heading. Then dev/RELEASING.md goes on."
