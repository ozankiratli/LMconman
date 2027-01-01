#!/usr/bin/env bash
# Runs LMconman's tests against a version of PostgreSQL and one of Python, in
# containers made for it, with a database and a configuration of their own, so that
# it touches nothing of this machine's. make test runs it, before a release:
#
#   tests/versions/run.sh 16:3.11 [18:3.14 ...]
#
# Each pair is a version of PostgreSQL and one of Python, and has four containers,
# which are removed at the end; two pairs run at the same time. The containers
# are given the files git tracks or would track, and git's own. Two tests are not
# run by it: tests/install/test_install.sh, which makes containers of its own, and
# tests/install/test_units.sh, which needs systemd. Needs Docker and the network.

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
(( $# > 0 )) || { sed -n '2,/^$/s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 2; }
work=$(mktemp -d)
prefix=lmcm-release-$$
parts=(backend-0 backend-1 backend-2 others)
names=()
for pair; do
  [[ $pair =~ ^[0-9]+:3\.[0-9]+$ ]] || { echo "$pair is not a pair such as 16:3.11" >&2; exit 2; }
  names+=("${parts[@]/#/${pair/:/-}-}")
done
trap 'docker rm -f "${names[@]/#/$prefix-}" > /dev/null 2>&1; rm -rf -- "$work"' EXIT

mkdir "$work/context"
cp -- "$root/tests/versions/"{Dockerfile,inside.sh} "$root/install/requirements.txt" "$work/context/"
(cd "$root" && { git ls-files -z --cached --others --exclude-standard; printf '.git\0'; } |
  tar --null --ignore-failed-read -T - -cf "$work/files.tar" 2> /dev/null)

# part PAIR NAME: runs the part NAME of the tests on PAIR.
part() {
  local image=lmcm-release-test:${1/:/-} machine=$prefix-${1/:/-}-$2
  docker run -d --name "$machine" -e POSTGRES_HOST_AUTH_METHOD=trust --entrypoint sleep "$image" infinity > /dev/null &&
    docker exec "$machine" mkdir /work &&
    docker exec -i "$machine" tar -C /work --no-same-owner -xf - < "$work/files.tar" &&
    docker exec "$machine" bash /inside.sh "$2"
}

status=0
for pair; do
  docker build -q --build-arg POSTGRES="${pair%:*}" --build-arg PYTHON="${pair#*:}" \
    -t "lmcm-release-test:${pair/:/-}" "$work/context" > "$work/build-${pair/:/-}" 2>&1 &
done
wait
started=0
for pair; do
  (( started++ % 2 || started == 1 )) || wait
  for name in "${parts[@]}"; do
    (part "$pair" "$name" > "$work/$name-${pair/:/-}" 2>&1; echo $? > "$work/$name-${pair/:/-}.status") &
  done
done
wait
for pair; do
  printf 'PostgreSQL %s, Python %s\n' "${pair%:*}" "${pair#*:}"
  for name in "${parts[@]}"; do
    cat "$work/$name-${pair/:/-}"
    [[ $(cat "$work/$name-${pair/:/-}.status") == 0 ]] || { status=1; printf 'FAILED  the part %s\n' "$name"; }
  done
  docker image inspect "lmcm-release-test:${pair/:/-}" > /dev/null 2>&1 || cat "$work/build-${pair/:/-}"
done
exit "$status"
