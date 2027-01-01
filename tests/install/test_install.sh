#!/usr/bin/env bash
# shellcheck disable=SC2016  # what is in single quotes is for the container's shell
# Tests install/install.sh and lmcmctl on Debian, in Docker containers that run systemd. It
# makes the three images debian/Dockerfile describes, gives each container the
# files git tracks or would track, never config/ or install.config, and removes
# the containers when it ends; the images stay, for the next run. The six cases
# run at the same time, each in a container of its own. They use no port of this
# machine, and run with --privileged, which systemd needs. The commands for
# removing LMconman, and Apache's site and commands, come from docs/manual.md.
#
#   tests/install/test_install.sh [CASE...]
#
# The cases are bare, typed, file, failing, updated and proxied; without any, all
# are run.
#
# Needs Docker, gpg, and the network for Debian's and Python's packages.

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
work=$(mktemp -d)
prefix=lmcm-test-$$
cases=(bare typed file failing updated proxied)
(( $# == 0 )) || cases=("$@")
trap 'docker rm -f "${cases[@]/#/$prefix-}" > /dev/null 2>&1; gpgconf --kill all; rm -rf -- "$work"' EXIT

status=
out=
machine=

# check NAME CONDITION...: reports CONDITION, a test command, as passed or failed.
check() {
  local name=$1
  shift
  if "$@"; then
    printf 'ok    %s\n' "$name"
  else
    printf 'FAIL  %s\n' "$name"
  fi
}

is() { [[ $1 == "$2" ]] || { printf '      %s, not %s\n' "${1:-nothing}" "$2"; return 1; }; }
says() { grep -qF -- "$1" <<< "$out" || { tail -15 <<< "$out" | sed 's/^/      /'; return 1; }; }

# in_it COMMAND...: runs COMMAND as root in the container of the case.
in_it() { docker exec -i "$machine" "$@"; }

# run COMMAND...: the same, keeping its status and everything it printed.
run() {
  out=$(in_it "$@" 2>&1 < "${input:-/dev/null}")
  status=$?
}

# installed: whether the last run installed, showing what it said when not.
installed() { (( status == 0 )) || { tail -40 <<< "$out" | sed 's/^/      /'; return 1; }; }

# start NAME IMAGE: starts a container and puts LMconman's files in /root/copy.
start() {
  machine=$prefix-$1
  docker run -d --name "$machine" --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock "$2" > /dev/null || exit 1
  booted
  in_it mkdir /root/copy
  git -C "$root" ls-files -z --cached --others --exclude-standard |
    tar -C "$root" --null --ignore-failed-read -T - -cf - 2> /dev/null | in_it tar -C /root/copy --no-same-owner -xf -
  # A version of the test's own, later than any released, with 9.0.2 to follow it.
  in_it sh -c 'echo 9.0.1 > /root/copy/VERSION'
}

# booted: waits until systemd in the container has started everything.
booted() {
  for _ in {1..60}; do
    [[ $(in_it systemctl is-system-running 2> /dev/null) =~ running|degraded ]] && return 0
    sleep 0.5
  done
  echo "FAIL  systemd did not start in $machine"
  exit 1
}

# answering: waits until LMconman answers.
answering() {
  for _ in {1..60}; do
    in_it python3 -c 'import urllib.request as u; u.urlopen("http://127.0.0.1:8642/api/health")' 2> /dev/null && return 0
    sleep 0.5
  done
  return 1
}

may_read() { in_it runuser -u "$1" -- test -r "$2"; }
may_not_read() { ! may_read "$@"; }
gone() { ! in_it test -e "$1"; }
there() { in_it test -e "$1"; }
mode_of() { in_it stat -c '%U:%G %a' -- "$1"; }
digest() { in_it sh -c "cat $1 | sha256sum"; }

# set_answer KEY VALUE: writes KEY into install.config, in place of the one there.
set_answer() { in_it sed -i "s|^$1=.*|$1=$2|" /root/copy/install.config; }

case_bare() {
  echo "A machine without what LMconman needs"
  start bare lmcm-test-bare
  run /root/copy/install/install.sh --check
  check "stops" is "$status" 1
  check "  names Python's venv" says "Python's venv module"
  check "  names psql" says "psql of PostgreSQL 16 or newer"
  check "  and pg_dump" says "pg_dump of PostgreSQL 16 or newer"
  check "  and nothing was changed" gone /opt/lmcm
}

case_typed() {
  local input before hidden all
  echo "The answers typed, and the packages from PyPI"
  start typed lmcm-test-ready
  docker cp -q "$root/tests/install/debian/person.py" "$machine:/root/person.py"
  run /root/copy/install/install.sh --check
  check "--check finds nothing missing" is "$status" 0
  check "  and makes nothing" gone /root/copy/install.config
  # An address refused and then a good one, the defaults, a password typed, and Ctrl+C
  # at the database user.
  printf '%s\n' 'lmconman' 'https://lmconman.example.lan' '' '' '' '' 'typed "owner" $pw' '^C' > "$work/typed"
  input=$work/typed
  run python3 /root/person.py types /root/copy/install/install.sh
  input=
  check "Ctrl+C at a question: stops" test "$status" -ne 0
  check "  refuses an address without http" says "it has to be http:// or https://"
  check "  says where the answers are" says "Your answers so far are in /root/copy/install.config"
  check "  never shows the password" is "$(grep -c 'typed .owner' <<< "$out")" 0
  check "  keeps them, for their owner alone" is "$(mode_of /root/copy/install.config)" "root:root 600"
  check "  as typed" in_it grep -qxF 'DB_ADMINPW="typed "owner" $pw"' /root/copy/install.config
  check "  and leaves what was not asked yet empty" is \
    "$(in_it grep -cE '^(DB_USER|DB_PASSWORD|STATE_SECRET|CONNECTION_KEY|DATA_PATH|PACKAGES|NEXTCLOUD_LOGIN)=$' /root/copy/install.config)" 7
  check "  and no other file of it" is "$(in_it sh -c 'ls /root/copy/install.config.* | wc -l')" 1
  # From the question it was stopped at: the other password typed, a data folder of its
  # own, Nextcloud with an answer, an address and an id refused and then good ones, and
  # the last question.
  printf '%s\n' '' "typed 'app' \\pw" '' '' '/srv/lmconman' '' 'maybe' 'y' \
    'https://lmconman.example.lan/auth/nextcloud/callback' 'https://cloud.example.lan' 'made up' 'made-up-id' 'typed-nc-secret' 'y' > "$work/typed"
  input=$work/typed
  run python3 /root/person.py types /root/copy/install/install.sh
  input=
  check "run again, it goes on from that question, and installs" installed
  (( status == 0 )) || exit 1
  check "  saying whose answers it uses" says "Using the answers in /root/copy/install.config"
  check "  without asking again" is "$(grep -c '^Instance address\|^Database owner' <<< "$out")" 0
  check "  the password typed before is the owner's" in_it grep -qF 'typed "owner" $pw' /opt/lmcm/config/.env
  check "  says what is left" says "make the first account at once"
  check "  asks for yes or no before anything of Nextcloud" says "it has to be yes or no"
  check "  refuses the callback's address as Nextcloud's" says "that is LMconman's own address"
  check "  says what to do in Nextcloud after asking for its address, and before its client" is \
    "$(grep -o "^Your Nextcloud server's address\|^Register LMconman in Nextcloud\|^Nextcloud client ID" <<< "$out" | uniq | paste -sd,)" \
    "Your Nextcloud server's address,Register LMconman in Nextcloud,Nextcloud client ID"
  check "  with that address" says "Open https://cloud.example.lan and sign in"
  check "  gives the address Nextcloud needs" says "Redirection URI:  https://lmconman.example.lan/auth/nextcloud/callback"
  check "  refuses a client id with a space" says "it has a space in it"
  check "  never shows a password" is "$(grep -c 'typed .owner\|typed .app\|typed-nc' <<< "$out")" 0
  run python3 /root/person.py nextcloud
  check "  and signing in with Nextcloud goes there, with that id and address" is "$out" \
    "cloud.example.lan made-up-id https://lmconman.example.lan/auth/nextcloud/callback"
  check "  removes install.config" gone /root/copy/install.config
  check "  and its mark of an unfinished run" gone /opt/lmcm/.installing
  check "the code is lmcm-update's" is "$(mode_of /opt/lmcm/lib/lmcm/app.py)" "lmcm-update:lmcm-update 644"
  check "config.yml is read by lmcm" is "$(mode_of /opt/lmcm/config/config.yml)" "lmcm-update:lmcm 640"
  check ".env by lmcm-update alone" is "$(mode_of /opt/lmcm/config/.env)" "lmcm-update:lmcm-update 600"
  check "  lmcm may not read it" may_not_read lmcm /opt/lmcm/config/.env
  check "  and another user reads neither" may_not_read nobody /opt/lmcm/config/config.yml
  check "the storage folder is lmcm's" is "$(mode_of /srv/lmconman/storage)" "lmcm:lmcm 700"
  check "the dumps' folder is lmcm-update's" is "$(mode_of /srv/lmconman/backups)" "lmcm-update:lmcm-update 700"
  check "lmcm runs it" is "$(in_it sh -c 'stat -c %U /proc/$(systemctl show -P MainPID lmcm)')" lmcm
  check "systemd finds nothing wrong with the units" is "$(in_it sh -c 'systemd-analyze verify /etc/systemd/system/lmcm* 2>&1')" ""
  check "the refresh has run, without failing" is "$(in_it systemctl show -P Result lmcm-refresh.service)" success
  check "  and its timer waits" is "$(in_it systemctl is-active lmcm-refresh.timer)" active

  echo "Using it, stopping it, and starting the machine again"
  in_it systemd-run -q --unit=made-up-model python3 /root/person.py serves
  sleep 1
  in_it python3 /root/person.py begins > "$work/begins" 2>&1 &
  for _ in {1..40}; do grep -q "being written\|Error" "$work/begins" && break; sleep 0.5; done
  out=$(< "$work/begins")
  check "an account, a model server, an upload and a chat" says "being written"
  check "  the upload is lmcm's alone" is "$(in_it sh -c "find /srv/lmconman/storage -type f -printf '%u %m\n'")" "lmcm 600"
  in_it systemctl stop lmcm
  check "stopped while a reply is written: ends by itself" is "$(in_it systemctl show -P Result lmcm)" success
  wait
  docker restart -t 60 "$machine" > /dev/null
  booted
  check "the machine started again: LMconman answers, unasked" answering
  in_it systemd-run -q --unit=made-up-model python3 /root/person.py serves
  sleep 1
  run python3 /root/person.py returns
  check "  with everything there, the key opened, and the reply stored as stopped" is "$out" \
    '{"files": 1, "models": 2, "check": null, "messages": [["user", "complete"], ["assistant", "stopped"]]}'
  before=$(in_it runuser -u postgres -- psql -d lmcm_db -Atc "SELECT max(checked_at) FROM connections")
  in_it systemctl start lmcm-refresh.service
  check "  and the refresh opens the key too" is "$(in_it runuser -u postgres -- psql -d lmcm_db -Atc \
    "SELECT count(*) FROM connections WHERE check_error IS NULL AND checked_at > '$before'")" 1
  in_it sh -c 'kill -9 $(systemctl show -P MainPID lmcm)'
  sleep 2
  check "killed: it is started again" answering
  hidden=$(in_it sh -c 'nsenter -m -t $(systemctl show -P MainPID lmcm) runuser -u lmcm -- ls /proc | grep -c "^[0-9]"')
  all=$(in_it sh -c 'ls /proc | grep -c "^[0-9]"')
  check "  and sees its own processes alone ($hidden of $all)" test "$hidden" -lt "$((all / 2))"

  before=$(digest "/opt/lmcm/config/config.yml /opt/lmcm/config/.env")
  run /root/copy/install/install.sh --yes
  check "installed once more: says it is there already" says "already installed"
  check "  and changes nothing" is "$(digest "/opt/lmcm/config/config.yml /opt/lmcm/config/.env")" "$before"
  run runuser -u lmcm-update -- /opt/lmcm/install/build_schema.sh --rebuild
  check "a rebuild not confirmed: stops" is "$status" 1
  check "  after a dump into its folder" is "$(in_it sh -c 'ls /srv/lmconman/backups | wc -l')" 1

  in_it systemctl stop lmcm
  in_it sh -c 'echo "CREATE TABLE made_up (n int);" > /opt/lmcm/db/migrations/99.0.0.sql'
  in_it systemctl start lmcm
  sleep 3
  run journalctl -u lmcm -n 5 -o cat --no-pager
  check "a version that changes the database: does not start, and names the command" says \
    "lacks what version 99.0.0 changed in it; stop LMconman and run /opt/lmcm/lmcmctl db migrate"
  run runuser -u lmcm -- /opt/lmcm/lmcmctl db migrate
  check "  which lmcm cannot run" is "$status" 1
  in_it systemctl stop lmcm
  run /opt/lmcm/lmcmctl db migrate
  check "  and root can" says "Applied to lmcm_db: 99.0.0"
  check "  after a dump" is "$(in_it sh -c 'ls /srv/lmconman/backups | wc -l')" 2
  in_it systemctl start lmcm
  check "  and then it starts" answering
}

case_file() {
  local wrong secrets password
  echo "The answers in install.config, and runs that stop"
  start file lmcm-test-ready
  in_it mkdir /srv/empty
  in_it sh -c 'python3 -m venv /root/venv && /root/venv/bin/pip download -q --disable-pip-version-check --require-hashes \
    -r /root/copy/install/requirements-hashes.txt -d /srv/wheels' > "$work/wheels" 2>&1 &
  run /root/copy/install/install.sh --yes
  check "no terminal and no address: stops" says "does not give: PUBLIC_URL"
  in_it cp /root/copy/install.config.template /root/copy/install.config
  in_it chmod 644 /root/copy/install.config
  run /root/copy/install/install.sh --yes
  check "install.config others can read: stops" says "others on this machine can open"
  in_it chmod 600 /root/copy/install.config
  set_answer PUBLIC_URL https://lmconman.example.lan
  for wrong in "DB_NAME|postgres" "DB_PORT|99999" "DATA_PATH|/home/x/files" "DATA_PATH|/srv/../etc" \
    "NEXTCLOUD_LOGIN|maybe" "NEXTCLOUD_URL|https://cloud.example.lan" "DB_USER|lmcm_db_admin" "PACKAGES|/not/there" 'DB_NAME|$(touch /root/ran)'; do
    in_it cp /root/copy/install.config /root/kept
    set_answer "${wrong%%|*}" "${wrong#*|}"
    run /root/copy/install/install.sh --yes
    check "${wrong/|/=}: stops" says "${wrong%%|*}"
    in_it cp /root/kept /root/copy/install.config
  done
  check "  and nothing in it is run" gone /root/ran
  in_it sh -c 'echo NOT_A_SETTING=1 >> /root/copy/install.config'
  run /root/copy/install/install.sh --yes
  check "a setting it does not know: stops" says "NOT_A_SETTING is not one"
  in_it sed -i '/NOT_A_SETTING/d' /root/copy/install.config
  in_it sh -c 'mkdir /opt/lmcm && echo mine > /opt/lmcm/file'
  run /root/copy/install/install.sh --yes
  check "an /opt/lmcm that is something else: stops" says "is not an installation of LMconman"
  check "  and leaves it" there /opt/lmcm/file
  in_it rm -r /opt/lmcm
  in_it sh -c 'mkdir -p /var/lib/lmcm/storage && echo mine > /var/lib/lmcm/storage/file'
  run /root/copy/install/install.sh --yes
  check "a storage folder with something in it: stops" says "is not an empty folder"
  check "  and leaves it" there /var/lib/lmcm/storage/file
  in_it rm -r /var/lib/lmcm
  in_it systemd-run -q --unit=other python3 -m http.server --bind 127.0.0.1 8642
  sleep 1
  run /root/copy/install/install.sh --yes
  check "the port is taken: stops" says "port 8642 on 127.0.0.1, which another program is using"
  in_it systemctl stop other
  check "after all of them, nothing was made" gone /opt/lmcm

  set_answer PACKAGES /srv/empty
  run /root/copy/install/install.sh --yes
  check "packages that cannot be had: stops" is "$status" 1
  check "  says where" says "stopped while: Installing its Python packages"
  check "  keeps install.config, its owner's alone" is "$(mode_of /root/copy/install.config)" "root:root 600"
  secrets=$(in_it grep -E '^(DB_ADMINPW|DB_PASSWORD|STATE_SECRET|CONNECTION_KEY)=' /root/copy/install.config)
  check "  with four secrets made" is "$(grep -cE '="[A-Za-z0-9_-]{43}"$' <<< "$secrets")" 4
  wait
  set_answer PACKAGES /srv/wheels
  in_it runuser -u postgres -- createdb lmcm_db
  run /root/copy/install/install.sh --yes
  check "a database there without its roles: stops" says "only part of what LMconman needs: the database lmcm_db"
  in_it runuser -u postgres -- dropdb lmcm_db
  run /root/copy/install/install.sh --yes
  check "put right, the next run installs, its packages from a folder" installed
  password=$(sed -n 's/^DB_PASSWORD="\(.*\)"/\1/p' <<< "$secrets")
  check "  with the secrets the first run made" in_it grep -qF -- "${password:-none}" /opt/lmcm/config/config.yml
  check "  and LMconman answers" answering
  check "  and install.config is gone" gone /root/copy/install.config

  echo "Removing it with the manual's commands, and installing it again"
  sed -n '/^## Uninstalling$/,/^## /p' "$root/docs/manual.md" | sed -n '/^```$/,/^```$/{/^```$/!p}' > "$work/removal"
  check "the manual gives the commands" grep -q userdel "$work/removal"
  docker cp -q "$work/removal" "$machine:/root/removal"
  run sh -ec 'cd /root && . /root/removal'
  check "each of them works" installed
  run pg_restore -l /root/lmcm_db.dump
  check "  the dump it keeps has the accounts" says "TABLE DATA public accounts"
  check "  and nothing of LMconman is left" is "$(in_it sh -c 'ls -d /opt/lmcm /var/lib/lmcm \
    /etc/systemd/system/*lmcm* /etc/systemd/system/*/*lmcm*; getent passwd lmcm lmcm-update; getent group lmcm lmcm-update; \
    runuser -u postgres -- psql -d postgres -Atc "SELECT rolname FROM pg_roles WHERE rolname LIKE '\''lmcm%'\'' \
      UNION SELECT datname FROM pg_database WHERE datname LIKE '\''lmcm%'\''"' 2> /dev/null)" ""
  in_it install -m 600 /root/copy/install.config.template /root/copy/install.config
  set_answer PUBLIC_URL https://lmconman.example.lan
  set_answer PACKAGES /srv/wheels
  run /root/copy/install/install.sh --yes
  check "  so it installs again" installed
}

# sql QUERY: QUERY's answer from LMconman's database in the container.
sql() { in_it runuser -u postgres -- psql -d lmcm_db -Atc "$1"; }

# new_copy FOLDER VERSION: makes FOLDER a copy of LMconman of a later VERSION,
# which changes the database, brings a file and changes a unit file.
new_copy() {
  in_it cp -r /root/copy "$1"
  in_it sh -ec "cd $1
    echo $2 > VERSION
    printf '## [$2] - 2027-01-01\n\nIt brings a made-up file.\n\n### Commits\n\n- none\n' >> CHANGELOG.md
    echo brought > brought
    echo brought >> install/program.txt
    sed -i 's/^Description=LMconman, .*/Description=LMconman $2/' install/systemd/lmcm.service
    echo 'ALTER TABLE accounts ADD COLUMN made_up text;' > db/migrations/$2.sql"
}

# publish FOLDER VERSION: makes the LMconman in the container's FOLDER the release
# VERSION, signed here with the key made up for the test.
publish() {
  local name=lmconman-$2.tar here=$work/releases-${machine##*-}
  mkdir -p "$here"
  in_it sh -ec "cd $1; tar --transform 's,^,lmconman-$2/,' -cf - \$(cat install/program.txt) install.config.template" > "$here/$name"
  tar -tf "$here/$name" "lmconman-$2/VERSION" > /dev/null || { echo "FAIL  the made-up release $2 is not an archive"; exit 1; }
  gpg --batch --quiet --yes --armor --detach-sign --output "$here/$name.asc" "$here/$name"
  tar -C "$here" -cf - "$name" "$name.asc" | in_it tar -C /srv/releases --no-same-owner -xf -
}

# as_it_was VERSION: whether VERSION runs and answers, with its database and
# nothing left of an update.
as_it_was() {
  local now
  now="$(in_it cat /opt/lmcm/VERSION) $(sql "SELECT count(*) FROM pg_attribute WHERE attname = 'made_up' AND attnum > 0")
$(in_it sh -c 'ls -d /opt/lmcm/.release /opt/lmcm/.updating /opt/lmcm/.stopped /opt/lmcm/.older /opt/lmcm/next /opt/lmcm/brought 2> /dev/null')"
  is "$now" "$1 0
" && answering
}

# to_update NAME: starts the container NAME with LMconman installed, its packages
# from a folder, with an account and a chat, with /root/v2 a later version, not
# released yet, and with releases.py in the place of the project's website.
to_update() {
  start "$1" lmcm-test-ready
  docker cp -q "$root/tests/install/debian/person.py" "$machine:/root/person.py"
  in_it cp /root/copy/tests/install/debian/releases.py /root/releases.py
  in_it mkdir /srv/releases
  in_it sed -i 's|^REPOSITORY = .*|REPOSITORY = "http://127.0.0.1:9001/releases"|' /root/copy/lib/lmcm/releases.py
  gpg --export made-up@example.invalid | in_it sh -c 'cat > /root/copy/install/release-key.gpg'
  in_it systemd-run -q --unit=made-up-website python3 /root/releases.py
  in_it sh -c 'python3 -m venv /root/venv && /root/venv/bin/pip download -q --disable-pip-version-check --require-hashes \
    -r /root/copy/install/requirements-hashes.txt -d /srv/wheels' > "$work/wheels-$1" 2>&1
  in_it install -m 600 /root/copy/install.config.template /root/copy/install.config
  set_answer PUBLIC_URL https://lmconman.example.lan
  set_answer PACKAGES /srv/wheels
  run /root/copy/install/install.sh --yes
  check "installs" installed
  (( status == 0 )) || exit 1
  in_it systemd-run -q --unit=made-up-model python3 /root/person.py serves
  sleep 1
  in_it python3 /root/person.py begins > "$work/begins-$1" 2>&1 &
  for _ in {1..40}; do grep -q "being written\|Error" "$work/begins-$1" && break; sleep 0.5; done
  new_copy /root/v2 9.0.2
}

case_failing() {
  local tries
  echo "Updates that stop, that fail, and one cut off"
  to_update failing
  run /opt/lmcm/lmcmctl status
  check "lmcmctl status: all is well" is "$status" 0
  check "  and it says where" says "LMconman   9.0.1, in /opt/lmcm"
  run runuser -u lmcm -- /opt/lmcm/lmcmctl account list
  check "  lmcm itself cannot use it" says "run it with sudo, or as lmcm-update"

  run /opt/lmcm/lmcmctl upgrade --yes
  check "upgrade with nothing released: nothing to do" says "LMconman 9.0.1 is the latest version."
  check "  which is not an error" is "$status" 0
  publish /root/v2 9.0.2
  run /opt/lmcm/lmcmctl upgrade
  check "upgrade: says what comes" says "It brings a made-up file."
  check "  and that the database changes" says "The database is changed. It is dumped first."
  check "  no terminal and no --yes: stops" says "give --yes to go on"
  check "  and changes nothing" as_it_was 9.0.1
  run runuser -u lmcm-update -- /opt/lmcm/lmcmctl upgrade --yes
  check "upgrade without sudo: says so" says "run it with sudo"
  run /root/copy/lmcmctl upgrade --yes
  check "upgrade from a copy that is not installed: refused" says "was not installed with install/install.sh"
  run /opt/lmcm/lmcmctl update /root/v2
  check "update takes no folder" says "update takes nothing"
  in_it sh -c 'echo >> /srv/releases/lmconman-9.0.2.tar'
  run /opt/lmcm/lmcmctl upgrade --yes
  check "an archive changed after it was signed: refused" says "is not signed by LMconman's key, or was changed since"
  check "  all is as it was" as_it_was 9.0.1
  in_it rm /srv/releases/lmconman-9.0.2.tar.asc
  run /opt/lmcm/lmcmctl upgrade --yes
  check "  and one with no signature" says "has no lmconman-9.0.2.tar.asc"
  in_it systemctl stop made-up-website
  run /opt/lmcm/lmcmctl update
  check "no network: update says so" says "cannot be reached"
  check "  which is an error" is "$status" 1
  run /opt/lmcm/lmcmctl status
  check "  and status does not need it" is "$status" 0
  in_it systemd-run -q --unit=made-up-website python3 /root/releases.py
  sleep 1

  in_it cp -r /root/v2 /root/needs-more
  in_it sed -i 's/^    public_url = get(/    get("server.made_up", str)\n&/' /root/needs-more/lib/lmcm/config.py
  publish /root/needs-more 9.0.2
  run /opt/lmcm/lmcmctl upgrade --yes
  check "a version that needs a setting: stops, and names it" says "server.made_up is not set"
  check "  before stopping anything" says "nothing was changed. LMconman 9.0.1 runs as before"
  check "  all is as it was" as_it_was 9.0.1

  in_it cp -r /root/v2 /root/bad-migration
  in_it sh -c 'echo "SELECT no_such_function();" >> /root/bad-migration/db/migrations/9.0.2.sql'
  publish /root/bad-migration 9.0.2
  run /opt/lmcm/lmcmctl upgrade --yes
  check "a migration that fails: put back" says "LMconman 9.0.1 is back and working"
  check "  all is as it was" as_it_was 9.0.1

  in_it cp -r /root/v2 /root/does-not-start
  in_it sh -c 'echo "raise RuntimeError(\"made up\")" >> /root/does-not-start/lib/lmcm/app.py'
  publish /root/does-not-start 9.0.2
  run /opt/lmcm/lmcmctl upgrade --yes
  check "a version that does not start: put back" says "LMconman 9.0.1 is back and working"
  check "  with the reason shown" says "RuntimeError: made up"
  check "  all is as it was, the database too" as_it_was 9.0.1

  in_it cp -r /root/v2 /root/slow
  in_it sh -c 'echo "SELECT pg_sleep(120);" >> /root/slow/db/migrations/9.0.2.sql'
  publish /root/slow 9.0.2
  in_it systemd-run -q --unit=slow-update /opt/lmcm/lmcmctl upgrade --yes
  for tries in {1..120}; do
    [[ $(sql "SELECT count(*) FROM pg_stat_activity WHERE query LIKE '%pg_sleep(120)%' AND pid <> pg_backend_pid()") == 0 ]] || break
    sleep 0.5
  done
  run /opt/lmcm/lmcmctl status
  check "while an upgrade is going on, lmcmctl says so" says "an upgrade is going on, or was cut off"
  run /opt/lmcm/lmcmctl upgrade --yes
  check "  and begins no other" says "another upgrade is still going"
  docker kill "$machine" > /dev/null
  docker start "$machine" > /dev/null
  booted
  check "the power cut while the database is changed: it does not start by itself (seen after $tries tries)" is \
    "$(in_it systemctl is-active lmcm)" inactive
  run /opt/lmcm/lmcmctl upgrade --yes
  check "  the next lmcmctl upgrade puts the version back" says "LMconman 9.0.1 is back and working"
  check "  all is as it was" as_it_was 9.0.1
  in_it sh -c 'seq 150 >> /opt/lmcm/updates.log'
  run /opt/lmcm/lmcmctl log
  check "log: says where it is" says "Upgrade log, last 100 lines: /opt/lmcm/updates.log"
  check "  and shows its last 100 lines" is \
    "$(head -n 100 <<< "$out")" "$(in_it tail -n 100 /opt/lmcm/updates.log)"
  check "  it has the four that failed" is "$(in_it grep -c '9.0.1 -> 9.0.2 (update)$' /opt/lmcm/updates.log)" 4
}

case_updated() {
  local input
  echo "Updating it with lmcmctl, and going back"
  to_update updated
  publish /root/v2 9.0.2
  in_it rm -f /srv/asked
  run /opt/lmcm/lmcmctl
  check "lmcmctl alone: displays the version" is "${out%%$'\n'*}" "LMconman 9.0.1"
  check "  and the commands" says "lmcmctl account reset-password USERNAME"
  check "  and asks the website nothing" gone /srv/asked
  run /opt/lmcm/lmcmctl log
  check "log before any upgrade: says so, and where it will be" says "No upgrades yet. Upgrade log: /opt/lmcm/updates.log"
  run runuser -u lmcm-update -- /opt/lmcm/lmcmctl update
  check "update: there is a later version" says "LMconman 9.0.2 is available; 9.0.1 is installed."
  check "  telling the website nothing of this LMconman" is \
    "$(in_it sed -n 's/^User-Agent: //p' /srv/asked) $(in_it grep -c '0\.0\.1$' /srv/asked)" "LMconman 0"
  check "  says what it brings" says "It brings a made-up file."
  check "  and how to install it" says "sudo /opt/lmcm/lmcmctl upgrade"
  check "  nothing is changed" as_it_was 9.0.1
  echo y > "$work/yes"
  input=$work/yes
  run python3 /root/person.py types /opt/lmcm/lmcmctl upgrade
  input=
  check "upgrade, with y typed" installed
  check "  is what runs" is "$(in_it cat /opt/lmcm/VERSION /opt/lmcm/brought /opt/lmcm/previous/VERSION | paste -sd' ')" "9.0.2 brought 9.0.1"
  check "  its database is changed" is "$(sql 'SELECT count(made_up) FROM accounts')" 0
  check "  the account is there" is "$(sql 'SELECT count(*) FROM accounts')" 1
  check "  the service's file is the new one" is "$(in_it systemctl show -P Description lmcm)" "LMconman 9.0.2"
  check "  with the storage folder of this machine" in_it grep -qx 'ReadWritePaths=/var/lib/lmcm/storage' /etc/systemd/system/lmcm.service
  check "  its files are lmcm-update's" is "$(mode_of /opt/lmcm/lib/lmcm/app.py)" "lmcm-update:lmcm-update 644"
  run /opt/lmcm/lmcmctl status
  check "  lmcmctl status: all is well" is "$status" 0
  check "  nothing is left of the download" gone /opt/lmcm/.release
  run /opt/lmcm/lmcmctl update
  check "  lmcmctl update: nothing later" says "LMconman 9.0.2 is the latest version."
  run /opt/lmcm/lmcmctl log
  check "  the log has it" is "$(grep -c '9.0.1 -> 9.0.2 (update)$' <<< "$out")" 1

  sql "INSERT INTO accounts (account_id, username, display_name) VALUES ('later001', 'later', 'Later')" > /dev/null
  run /opt/lmcm/lmcmctl revert --check
  check "revert --check: says what is lost" says "EVERYTHING WRITTEN SINCE THEN IS LOST"
  run /opt/lmcm/lmcmctl revert --yes
  check "revert" installed
  check "  puts the version and its database back" as_it_was 9.0.1
  check "  without what was written since" is "$(sql "SELECT count(*) FROM accounts WHERE username = 'later'")" 0
  check "  and with what was there" is "$(sql 'SELECT count(*) FROM accounts')" 1
  check "  the service's file too" is "$(in_it systemctl show -P Description lmcm)" "LMconman, the Language Model Connection Manager"
  in_it sh -c 'echo "# mine" >> /etc/systemd/system/lmcm.service'
  run /opt/lmcm/lmcmctl revert --yes
  check "reverting the revert: 9.0.2 again" is "$(in_it cat /opt/lmcm/VERSION) $(sql 'SELECT count(made_up) FROM accounts')" "9.0.2 0"
  check "  a service file changed by hand is left, and it says so" says "lmcm.service was changed on this machine"
  check "  and is as it was" in_it grep -qx '# mine' /etc/systemd/system/lmcm.service
  run /root/copy/install/update.sh --yes
  check "an earlier version: refused" says "9.0.2 is installed, which is later"

  run /opt/lmcm/lmcmctl account reset-password "$(sql 'SELECT username FROM accounts')"
  check "lmcmctl account reset-password gives one" says "It has to be changed at the next sign-in"
  run /opt/lmcm/lmcmctl models refresh
  check "lmcmctl models refresh" is "$status" 0
  run /opt/lmcm/lmcmctl config check
  check "lmcmctl config check" says "LMconman can run with it."
  check "  shows no secret" is "$(grep -cF -- "$(in_it sed -n 's/^LMCONMAN_DB_ADMINPW="\(.*\)"/\1/p' /opt/lmcm/config/.env)" <<< "$out")" 0
  run /opt/lmcm/lmcmctl db backup
  check "lmcmctl db backup" says "Dumped lmcm_db to /var/lib/lmcm/backups/"
  run /opt/lmcm/lmcmctl db restore "${out##* to }"
  check "lmcmctl db restore while it runs: stops" says "LMconman is running. Stop it first"
}

# person WHAT: person.py through Apache, trusting the authority made for it alone.
person() {
  run env SITE=https://lmconman.example.lan SSL_CERT_FILE=/root/certificate/ca.crt python3 /root/person.py "$1"
}

case_proxied() {
  local site=/etc/apache2/sites-available/lmconman.conf pieces
  echo "Behind Apache, with the manual's site"
  start proxied lmcm-test-proxied
  docker cp -q "$root/tests/install/debian/person.py" "$machine:/root/person.py"
  in_it install -m 600 /root/copy/install.config.template /root/copy/install.config
  set_answer PUBLIC_URL https://lmconman.example.lan
  run /root/copy/install/install.sh --yes
  check "installs" installed
  (( status == 0 )) || exit 1
  in_it systemd-run -q --unit=made-up-model python3 /root/person.py serves
  in_it sh -c 'echo 127.0.0.1 lmconman.example.lan >> /etc/hosts; mkdir -m 700 /root/certificate'
  # The manual's commands for a certificate, with the passphrase they ask for.
  sed -n '/^##### The certificate$/,/^### /p' "$root/docs/manual.md" | sed -n '/^```$/,/^```$/{/^```$/!p}' |
    sed 's/-keyout ca.key/-passout pass:made-up &/; s/-CAkey ca.key/& -passin pass:made-up/' > "$work/certificate"
  docker cp -q "$work/certificate" "$machine:/root/certificate/commands"
  run sh -ec 'cd /root/certificate && . ./commands'
  check "the manual's commands make an authority and a certificate" installed
  check "  whose key is root's alone" is "$(mode_of /etc/ssl/lmconman/lmconman.key)" "root:root 600"
  sed -n '/^#### Apache Server Example$/,/^##### /p' "$root/docs/manual.md" > "$work/apache"
  sed -n '/^<VirtualHost \*:80>$/,/^```$/{/^```$/!p}' "$work/apache" |
    sed 's|/etc/letsencrypt/live/lmconman.example.lan/fullchain.pem|/etc/ssl/lmconman/lmconman.crt|
      s|/etc/letsencrypt/live/lmconman.example.lan/privkey.pem|/etc/ssl/lmconman/lmconman.key|' | in_it sh -c "cat > $site"
  check "the manual gives the site" is "$(in_it grep -c '^<VirtualHost' "$site")" 2
  grep '^sudo ' "$work/apache" > "$work/commands"
  check "  and its commands" is "$(wc -l < "$work/commands")" 4
  docker cp -q "$work/commands" "$machine:/root/commands"
  run sh -e /root/commands
  check "each of them works" installed
  person arrives
  check "HTTP leads to HTTPS; an account, a server; the largest file, and none larger" is "$out" \
    '{"page": "https://lmconman.example.lan/", "policy": 1, "largest": 26214400, "larger": "file_too_large"}'
  person streams
  pieces=${out#plain }
  check "a streamed reply comes word by word ($out pieces in 4 seconds)" test "${pieces//[^0-9]/}" -ge 15
  person waits
  check "a model silent for 8 seconds: the reply comes" is "$out" "whole complete word "
  in_it sed -i 's/ProxyTimeout 600/ProxyTimeout 3/' "$site"
  in_it systemctl reload apache2
  sleep 1
  person waits
  check "  with a ProxyTimeout of 3: cut off, and kept" is "$out" "cut complete word "
  in_it sed -i 's/ProxyRequests Off/&\n    SetOutputFilter DEFLATE/' "$site"
  in_it systemctl reload apache2
  sleep 1
  person streams
  pieces=${out#gzip }
  check "  and compressed, still word by word ($out pieces)" test "${pieces//[^0-9]/}" -ge 15
  check "  being compressed at all" says "gzip"
}

export GNUPGHOME=$work/gnupg
mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key made-up@example.invalid ed25519 sign never \
  2> "$work/gpg" || { cat "$work/gpg"; exit 1; }

for stage in bare ready proxied; do
  docker build -q --target "$stage" -t "lmcm-test-$stage" "$root/tests/install/debian" > "$work/build" 2>&1 ||
    { cat "$work/build"; exit 1; }
done

for case in "${cases[@]}"; do
  ("case_$case" || true; echo "finished") > "$work/$case.log" 2>&1 &
done
wait
failures=0
for case in "${cases[@]}"; do
  grep -vx finished "$work/$case.log"
  grep -qx finished "$work/$case.log" || echo "FAIL  the case ended early" | tee -a "$work/$case.log"
  failures=$((failures + $(grep -c '^FAIL' "$work/$case.log")))
done
printf '%d failed\n' "$failures"
(( failures == 0 ))
