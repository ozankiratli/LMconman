#!/usr/bin/env bash
#
# Refuse a release whose database migrations do not fit its version.
#
# Usage: dev/scripts/check-migrations.sh
#
# Compares db/migrations/ with the same folder at the previous tag, and refuses:
#
#  - a migration later than the version in VERSION, which no database would be given
#  - a released migration that has changed or is gone: databases have it already, and it
#    never runs again
#  - a new migration for a version already released, which a database past that version
#    was never given
#
# A migration that was forgotten is not something this can see. That is
# tests/db/test_upgrade.sh, which `make test` runs.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"
VERSION=$(cat VERSION)

die() { echo "check-migrations.sh: $*" >&2; exit 1; }

# later A B: whether the version A comes after B. A prerelease comes before its release.
later() {
    [ "$1" != "$2" ] && [ "$(printf '%s\n' "${1/-/\~}" "${2/-/\~}" | sort -V | tail -1)" = "${1/-/\~}" ]
}

for file in db/migrations/*.sql; do
    [ -e "$file" ] || continue
    name=$(basename "$file" .sql)
    ! later "$name" "$VERSION" || die "there is a migration for $name, which is after $VERSION"
done

# The newest tag that is not this version's own. On a tag push HEAD is that tag, so it
# is left out by name.
PREVIOUS_TAG=$(git describe --tags --abbrev=0 \
    --exclude "v$VERSION" --exclude "p$VERSION" --exclude "$VERSION-pre" 2>/dev/null || true)
if [ -z "$PREVIOUS_TAG" ]; then
    echo "  ok  the migrations fit $VERSION, and there is no previous release to compare them with"
    exit 0
fi
PREVIOUS=$(git show "$PREVIOUS_TAG:VERSION")

while read -r what file; do
    [ -n "$what" ] || continue
    [ "$what" = A ] || die "$file was released in $PREVIOUS_TAG and has changed since. Put it back, and write a new one"
    name=$(basename "$file" .sql)
    later "$name" "$PREVIOUS" || die "the new migration for $name belongs to a version already released, $PREVIOUS_TAG"
done <<< "$(git diff --name-status --no-renames "$PREVIOUS_TAG" -- 'db/migrations/*.sql')"

echo "  ok  the migrations fit $VERSION, and the released ones are as they were in $PREVIOUS_TAG"
