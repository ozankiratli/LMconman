#!/usr/bin/env bash
# Run in the container tests/versions/run.sh starts, as root, with LMconman's
# files in /work: starts PostgreSQL, makes a configuration and the database, and
# runs one part of the tests as the user tester, who is not root, since some of
# them need a file that cannot be read.
#
#   inside.sh backend-0   every third file of the backend's tests, from the first;
#                         backend-1 and backend-2, from the second and the third
#   inside.sh others      the database's, the scripts', the release's and the
#                         interface's

set -uo pipefail

ln -s /venv /work/.venv
chown -R tester:tester /work
docker-entrypoint.sh postgres > /tmp/postgres.log 2>&1 &
for _ in {1..120}; do
  pg_isready -q -h 127.0.0.1 && break
  sleep 0.5
done
pg_isready -q -h 127.0.0.1 || { cat /tmp/postgres.log; exit 1; }

export LMCONMAN_CONFIG_DIR=/home/tester/config
cd /work || exit 1
sudo -u tester python3 - "$LMCONMAN_CONFIG_DIR" <<'EOF'
import os, re, secrets, sys
from pathlib import Path

folder = Path(sys.argv[1])
folder.mkdir(mode=0o700)
text = Path("/work/config.yml.template").read_text()
for name, value in {"port: 8642": "port: 8644", "/var/lib/lmconman/storage": "/home/tester/storage",
                    "lmcm_db": "lmcm_scratch_db"}.items():
    text = text.replace(name, value)
text = re.sub(r'(?m)^(  (?:password|state_secret|client_id|client_secret|encryption_key): )""',
              lambda found: f'{found[1]}"{secrets.token_urlsafe(32)}"', text)
(folder / "config.yml").write_text(text)
(folder / ".env").write_text(
    f"LMCONMAN_DB_ADMINUSER=lmcm_scratch_db_admin\nLMCONMAN_DB_ADMINPW={secrets.token_urlsafe(32)}\n")
EOF
install/create_database.sh -h 127.0.0.1 -U postgres > /tmp/created.log 2>&1 || { cat /tmp/created.log; exit 1; }

failures=()
# test_it COMMAND...: runs COMMAND as tester, and shows what it printed when it
# fails, and its last lines when it does not.
test_it() {
  local log
  log=$(mktemp)
  # shellcheck disable=SC2024  # the log is root's
  if sudo -u tester --preserve-env=LMCONMAN_CONFIG_DIR -- "$@" > "$log" 2>&1; then
    printf 'passed  %s  (%s)\n' "$*" "$(tail -3 "$log" | paste -sd' ')"
  else
    printf 'FAILED  %s\n' "$*"
    cat "$log"
    failures+=("$*")
  fi
}

case $1 in
  backend-[0-2])
    modules=()
    number=0
    for file in tests/backend/test_*.py; do
      (( number++ % 3 != ${1#backend-} )) || modules+=("$(basename -- "$file" .py)")
    done
    test_it env PYTHONPATH=tests/backend .venv/bin/python -m unittest "${modules[@]}" ;;
  others)
    test_it tests/db/run.sh
    for name in build_schema migrate restore; do test_it "tests/install/test_$name.sh"; done
    test_it tests/db/test_upgrade.sh
    test_it tests/install/test_create_database.sh
    test_it tests/install/test_update.sh
    test_it .venv/bin/python tests/install/test_requirements.py
    test_it .venv/bin/python tests/install/test_configure.py
    test_it python3 -m unittest discover -s tests/release
    test_it node --test tests/web/ ;;
esac
(( ${#failures[@]} == 0 ))
