#!/usr/bin/env bash
# shellcheck disable=SC2016  # what is in single quotes is for the container's shell
# Tests install/install.sh on Debian, in Docker containers that run systemd. It
# makes the three images debian/Dockerfile describes, gives each container the
# files git tracks or would track, never config/ or install.config, and removes
# the containers when it ends; the images stay, for the next run. The four cases
# run at the same time, each in a container of its own. They use no port of this
# machine, and run with --privileged, which systemd needs. The commands for
# removing LMconman, and Apache's site and commands, come from docs/manual.md.
#
#   tests/install/test_install.sh
#
# Needs Docker, and the network for Debian's and Python's packages.

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
work=$(mktemp -d)
prefix=lmcm-test-$$
trap 'docker rm -f "$prefix-bare" "$prefix-typed" "$prefix-file" "$prefix-proxied" > /dev/null 2>&1; rm -rf -- "$work"' EXIT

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
  # An address refused and then a good one, the defaults, two passwords typed, a
  # storage folder of its own, and the last question.
  printf '%s\n' 'lmconman' 'https://lmconman.example.lan' '' '' '' '' 'typed "owner" $pw' '' "typed 'app' \\pw" \
    '' '' '/srv/lmconman/files' '' '' '' 'y' > "$work/typed"
  input=$work/typed
  run python3 /root/person.py types /root/copy/install/install.sh
  input=
  check "installs" installed
  (( status == 0 )) || exit 1
  check "  refuses an address without http" says "it has to be http:// or https://"
  check "  says what is left" says "make the first account at once"
  check "  never shows a password" is "$(grep -c 'typed .owner\|typed .app' <<< "$out")" 0
  check "  removes install.config" gone /root/copy/install.config
  check "  and its mark of an unfinished run" gone /opt/lmcm/.installing
  check "the code is lmcm-update's" is "$(mode_of /opt/lmcm/lib/lmcm/app.py)" "lmcm-update:lmcm-update 644"
  check "config.yml is read by lmcm" is "$(mode_of /opt/lmcm/config/config.yml)" "lmcm-update:lmcm 640"
  check ".env by lmcm-update alone" is "$(mode_of /opt/lmcm/config/.env)" "lmcm-update:lmcm-update 600"
  check "  lmcm may not read it" may_not_read lmcm /opt/lmcm/config/.env
  check "  and another user reads neither" may_not_read nobody /opt/lmcm/config/config.yml
  check "the storage folder is lmcm's" is "$(mode_of /srv/lmconman/files)" "lmcm:lmcm 700"
  check "the dumps' folder is lmcm-update's" is "$(mode_of /var/backups/lmcm)" "lmcm-update:lmcm-update 700"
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
  check "  the upload is lmcm's alone" is "$(in_it sh -c "find /srv/lmconman/files -type f -printf '%u %m\n'")" "lmcm 600"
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
  check "  after a dump into its folder" is "$(in_it sh -c 'ls /var/backups/lmcm | wc -l')" 1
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
  for wrong in "DB_NAME|postgres" "DB_PORT|99999" "STORAGE_PATH|/home/x/files" "STORAGE_PATH|/srv/../etc" \
    "BACKUP_PATH|/var/lib/lmconman/storage/dumps" "DB_USER|lmcm_db_admin" "PACKAGES|/not/there" 'DB_NAME|$(touch /root/ran)'; do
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
  in_it sh -c 'mkdir -p /var/lib/lmconman/storage && echo mine > /var/lib/lmconman/storage/file'
  run /root/copy/install/install.sh --yes
  check "a storage folder with something in it: stops" says "is not an empty folder"
  check "  and leaves it" there /var/lib/lmconman/storage/file
  in_it rm -r /var/lib/lmconman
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
  sed -n '/^## Removing LMconman$/,/^## /p' "$root/docs/manual.md" | sed -n '/^```$/,/^```$/{/^```$/!p}' > "$work/removal"
  check "the manual gives the commands" grep -q userdel "$work/removal"
  docker cp -q "$work/removal" "$machine:/root/removal"
  run sh -ec 'cd /root && . /root/removal'
  check "each of them works" installed
  run pg_restore -l /root/lmcm_db.dump
  check "  the dump it keeps has the accounts" says "TABLE DATA public accounts"
  check "  and nothing of LMconman is left" is "$(in_it sh -c 'ls -d /opt/lmcm /var/lib/lmconman /var/backups/lmcm \
    /etc/systemd/system/*lmcm* /etc/systemd/system/*/*lmcm*; getent passwd lmcm lmcm-update; getent group lmcm lmcm-update; \
    runuser -u postgres -- psql -d postgres -Atc "SELECT rolname FROM pg_roles WHERE rolname LIKE '\''lmcm%'\'' \
      UNION SELECT datname FROM pg_database WHERE datname LIKE '\''lmcm%'\''"' 2> /dev/null)" ""
  in_it install -m 600 /root/copy/install.config.template /root/copy/install.config
  set_answer PUBLIC_URL https://lmconman.example.lan
  set_answer PACKAGES /srv/wheels
  run /root/copy/install/install.sh --yes
  check "  so it installs again" installed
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
  sed -n '/^### The certificate$/,/^## /p' "$root/docs/manual.md" | sed -n '/^```$/,/^```$/{/^```$/!p}' |
    sed 's/-keyout ca.key/-passout pass:made-up &/; s/-CAkey ca.key/& -passin pass:made-up/' > "$work/certificate"
  docker cp -q "$work/certificate" "$machine:/root/certificate/commands"
  run sh -ec 'cd /root/certificate && . ./commands'
  check "the manual's commands make an authority and a certificate" installed
  check "  whose key is root's alone" is "$(mode_of /etc/ssl/lmconman/lmconman.key)" "root:root 600"
  sed -n '/^## Behind Apache$/,/^### /p' "$root/docs/manual.md" > "$work/apache"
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

for stage in bare ready proxied; do
  docker build -q --target "$stage" -t "lmcm-test-$stage" "$root/tests/install/debian" > "$work/build" 2>&1 ||
    { cat "$work/build"; exit 1; }
done

for case in bare typed file proxied; do
  ("case_$case" || true; echo "finished") > "$work/$case.log" 2>&1 &
done
wait
failures=0
for case in bare typed file proxied; do
  grep -vx finished "$work/$case.log"
  grep -qx finished "$work/$case.log" || echo "FAIL  the case ended early" | tee -a "$work/$case.log"
  failures=$((failures + $(grep -c '^FAIL' "$work/$case.log")))
done
printf '%d failed\n' "$failures"
(( failures == 0 ))
