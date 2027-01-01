#!/usr/bin/env bash
#
# Refuse a release that is not ready to go out.
#
# Usage: dev/scripts/check-release.sh <tag>
#
#     dev/scripts/check-release.sh v0.0.2
#     dev/scripts/check-release.sh p0.0.2-beta1
#
# Both release workflows run exactly this on the tag, and it runs the same here before
# the tag exists: everything is read from HEAD. It checks that
#
#  - the tag is the one VERSION asks for
#  - the changelog describes this version
#  - the migrations fit it
#  - the signature in dev/signatures/ is of the archive HEAD gives, by the key whose
#    public half is install/release-key.gpg
#  - for a release, there is a website to publish it with
#
# It runs none of LMconman's tests. `make test` does, before the signature is made.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"

die() { echo "check-release.sh: $*" >&2; exit 1; }

[ $# -eq 1 ] || die "give the tag: check-release.sh v0.0.2"
TAG=$1
VERSION=$(git show HEAD:VERSION)

# A prerelease is p<version> or <version>-pre, and a release v<version>. Each workflow
# answers to its own shapes, so a version under the other's tag would go to the wrong
# people.
case "$VERSION" in
    *-*) [[ $TAG == "p$VERSION" || $TAG == "$VERSION-pre" ]] || die "VERSION says $VERSION, which is tagged p$VERSION, not $TAG" ;;
    *)   [[ $TAG == "v$VERSION" ]] || die "VERSION says $VERSION, which is tagged v$VERSION, not $TAG" ;;
esac
echo "  ok  $TAG is the tag of $VERSION"

# What the gates below read from the working tree has to be what HEAD holds.
[ -z "$(git status --porcelain -- VERSION CHANGELOG.md db/migrations dev/signatures install/release-key.gpg site)" ] ||
    die "the version's files have changes that are not committed: see git status"

dev/scripts/changelog-section.sh "$VERSION" > /dev/null
echo "  ok  the changelog describes $VERSION"

dev/scripts/check-migrations.sh

python3 dev/tools/archive.py check

if [[ $VERSION != *-* ]]; then
    git cat-file -e HEAD:site/index.html 2> /dev/null ||
        die "site/index.html is not in the last commit. A release is published together with the website"
    echo "  ok  there is a website to publish it with"
fi
