#!/usr/bin/env bash
# Tests the unit files in install/systemd/ with systemd-analyze, which reads them
# without installing or starting anything. They are checked as copies with
# /opt/lmcm changed to this checkout, since the commands they name have to exist.
# Whether LMconman works under them is not tested here. Needs systemd 250 or
# newer.
#
#   tests/install/test_units.sh

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

failures=0

# check NAME CONDITION...: reports CONDITION, a test command, as passed or failed.
check() {
  local name=$1
  shift
  if "$@"; then
    printf 'ok    %s\n' "$name"
  else
    printf 'FAIL  %s\n' "$name"
    failures=$((failures + 1))
  fi
}

# verify FOLDER: whether systemd finds nothing to say about the units in FOLDER;
# prints what it says.
verify() {
  local said
  said=$(systemd-analyze verify --recursive-errors=no "$1"/lmcm* 2>&1) && [[ -z $said ]] && return 0
  printf '%s\n' "$said" | sed 's/^/      /'
  return 1
}

# settings FILE: its settings that limit what the service may do, sorted.
settings() {
  grep -E '^(Protect|Private|Restrict|NoNew|Capability|Lock|Memory|SystemCall|UMask)' "$1" | sort
}

mkdir "$work/units" "$work/broken"
for unit in "$root"/install/systemd/*; do
  sed "s|/opt/lmcm|$root|g" "$unit" > "$work/units/${unit##*/}"
done
check "systemd reads the three units and finds nothing wrong" verify "$work/units"

cp "$work/units"/* "$work/broken/"
sed -i 's/^ProtectHome=/ProtectHom=/' "$work/broken/lmcm.service"
not_verified() { ! verify "$1" > /dev/null; }
check "  a setting misspelled is found" not_verified "$work/broken"

same() { [[ -n $1 && $1 == "$2" ]]; }
check "both services are limited alike" same \
  "$(settings "$root/install/systemd/lmcm.service")" "$(settings "$root/install/systemd/lmcm-refresh.service")"

for service in lmcm lmcm-refresh; do
  check "$service: systemd's own rating of its exposure is at most 2.5 of 10" \
    systemd-analyze security --offline=yes --threshold=25 --no-pager "$work/units/$service.service" > "$work/$service.txt" 2>&1
  tail -2 "$work/$service.txt"
done

printf '%d failed\n' "$failures"
(( failures == 0 ))
