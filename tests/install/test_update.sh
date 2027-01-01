#!/usr/bin/env bash
# shellcheck disable=SC2030,SC2031,SC2034  # each run sets its own, in a subshell of its own
# Tests how install/update.sh exchanges one version for another, in a temporary
# folder in the place of /opt/lmcm, with made-up versions. The exchange is cut off
# at each command that changes a file, one after another, and undone; the undoing
# is cut off at each of its own, and run again. It needs neither root nor a
# database. The whole update, on Debian, is in test_install.sh.
#
#   tests/install/test_update.sh

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export LC_ALL=C.UTF-8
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

is() { [[ $1 == "$2" ]] || { printf '      %s, not %s\n' "${1:-nothing}" "$2"; return 1; }; }

# shellcheck source=install/update.sh
. "$root/install/update.sh"
set +e +u
target=$work/lmcm

# cut COMMAND ARGS...: runs COMMAND, unless it is the one numbered cut_at, at which
# the subshell it is in ends, before it or after it.
count=0
cut_at=0
cut_after=
cut() {
  count=$((count + 1))
  if (( count == cut_at )); then
    [[ -z $cut_after ]] || command "$@"
    exit 99
  fi
  command "$@"
}
mv() { cut mv "$@"; }
rm() { cut rm "$@"; }
cp() { cut cp "$@"; }
sync() { :; }
# Makes the folder, without the owner, which needs root.
install() { cut mkdir -p "${@: -1}"; }

# made VERSION ENTRY...: prints nothing; makes a version in the current folder.
made() {
  local version=$1 entry
  shift
  for entry; do
    mkdir "$entry"
    echo "$version" > "$entry/file"
  done
  echo "$version" > lmcmctl
  echo "$version" > VERSION
}

# start KIND: makes an installation of 0.0.2, updated from 0.0.1 before, about to
# go to 0.0.3, or back to 0.0.1.
start() {
  command rm -rf "$target"
  mkdir -p "$target/config" "$target/previous" "$target/next" "$target/.updating"
  echo settings > "$target/config/config.yml"
  (cd "$target" && made 0.0.2 lib db left-out .venv)
  (cd "$target/previous" && made 0.0.1 lib db .venv && echo a-dump > .dump)
  printf '%s\n' "$1" > "$target/.updating/kind"
  printf '%s\n' lib db left-out VERSION .venv > "$target/.updating/out"
  if [[ $1 == update ]]; then
    (cd "$target/next" && made 0.0.3 lib db brought .venv)
    printf '%s\n' lib db brought VERSION .venv > "$target/.updating/in"
  else
    command rmdir "$target/next"
    command mv "$target/previous" "$target/next"
    printf '%s\n' lib db VERSION .venv > "$target/.updating/in"
  fi
  echo ready > "$target/.updating/phase"
}

# tree: prints every file but the journal's, with what is in it.
tree() {
  (cd "$target" && find . -path ./.updating -prune -o -type f -print | sort | xargs head -v -n 5)
}

# before KIND: prints the tree that undoing has to end at: the version that ran in
# its place, the one before it in previous/, and nothing in next/.
before() {
  start "$1"
  if [[ $1 == update ]]; then
    command rm -rf "$target/next"
  else
    command mv "$target/next" "$target/previous"
  fi
  tree
}

# sweep KIND AFTER: cuts the exchange off at each of its commands, before it or,
# with AFTER, after it, and its undoing at each of its own; prints how many runs
# there were, how many did not end as it was before, and at how many cuts lmcmctl
# was missing.
sweep() {
  local kind=$1 cut_after=$2 first second status runs=0 wrong=0 toolless=0 whole
  target=$work/$kind$cut_after/lmcm
  whole=$(before "$kind")
  for (( first = 1; ; first++ )); do
    start "$kind"
    (cut_at=$first; exchange; exit 0)
    (( $? == 99 )) || break
    command cp -a "$target" "$target.cut"
    for (( second = 1; ; second++ )); do
      command rm -rf "$target"
      command cp -a "$target.cut" "$target"
      [[ -s $target/lmcmctl ]] || toolless=$((toolless + 1))
      (cut_at=$second; exchange_back; exit 0)
      status=$?
      [[ -s $target/lmcmctl ]] || toolless=$((toolless + 1))
      (exchange_back)
      runs=$((runs + 1))
      if [[ $(tree) != "$whole" ]]; then
        wrong=$((wrong + 1))
        (( wrong > 1 )) || diff <(printf '%s\n' "$whole") <(tree) |
          sed "s/^/      cut at $first ${cut_after:+after }then $second: /" | head -20 >&2
      fi
      (( status == 99 )) || break
    done
    command rm -rf "$target.cut"
  done
  printf '%d %d %d\n' "$runs" "$wrong" "$toolless"
}

for kind in update revert; do
  sweep "$kind" '' > "$work/$kind.counts" &
  sweep "$kind" after > "$work/$kind-after.counts" &
done
wait

for kind in update revert; do
  start "$kind"
  (exchange)
  came=0.0.3
  [[ $kind == update ]] || came=0.0.1
  check "$kind: the one that comes is in its place" is \
    "$(cat "$target"/{lib/file,db/file,.venv/file,VERSION,lmcmctl} | sort -u)" "$came"
  check "  the one that left is whole in previous/" is \
    "$(cat "$target"/previous/{lib/file,db/file,left-out/file,.venv/file,VERSION,lmcmctl} | sort -u)" 0.0.2
  check "  what only it had is gone from the top" test ! -e "$target/left-out"
  check "  and the configuration is untouched" is "$(cat "$target/config/config.yml")" settings

  read -r runs wrong toolless < <(awk '{ r += $1; w += $2; t += $3 } END { print r, w, t }' "$work/$kind"*.counts)
  check "$kind: cut off anywhere, and its undoing too: all is as it was ($runs runs)" is "$wrong" 0
  check "  enough of them to mean something" test "$runs" -gt 100
  check "  and lmcmctl is there at every one" is "$toolless" 0
done

while read -r later earlier; do
  check "$later is later than $earlier" is_later "$later" "$earlier"
  check "  and not the other way" is "$(is_later "$earlier" "$later" && echo yes)" ""
done <<'EOF'
0.0.2 0.0.1
0.0.10 0.0.9
0.0.2 0.0.2-beta1
0.0.2-beta10 0.0.2-beta2
1.0.0 0.9.9
EOF
check "a version is not later than itself" is "$(is_later 0.0.1 0.0.1 && echo yes)" ""

mkdir -p "$work/bad/install"
for entry in ../x a/b '' ..; do
  printf 'lib\n%s\n' "$entry" > "$work/bad/install/program.txt"
  check "a list naming '$entry' is refused" is "$( (program_of "$work/bad") > /dev/null 2>&1; echo $?)" 1
done
check "everything the list of files names is there" is \
  "$(program_of "$root" | while read -r entry; do [[ -e $root/$entry ]] || echo "$entry"; done)" ""

printf '%d failed\n' "$failures"
(( failures == 0 ))
