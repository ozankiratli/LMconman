#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_settings
# Tests install/dump_database.sh and install/restore_database.sh against a real
# database: the one named by the configuration in LMCONMAN_CONFIG_DIR, whose
# schema it destroys. It refuses to run without LMCONMAN_CONFIG_DIR, or with it
# naming config/. The dumps go into a temporary folder.
#
#   LMCONMAN_CONFIG_DIR=.tmp/scratch/config tests/install/test_restore.sh

set -uo pipefail

# shellcheck source=tests/database.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/../database.sh"
read_settings db_host=db.host db_port=db.port db_name=db.dbname \
  admin_user=owner.user app_user=db.user admin_password=owner.password app_password=db.password
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -m 700 "$work/config"
"$python" -I - "$config" "$work/config/config.yml" "$work/dumps" <<'PY' || exit 1
import sys, yaml
settings = yaml.safe_load(open(sys.argv[1]))
settings["db"]["backup_path"] = sys.argv[3]
yaml.safe_dump(settings, open(sys.argv[2], "w"))
PY
[[ ! -e $env_file ]] || cp -- "$env_file" "$work/config/.env"
export LMCONMAN_CONFIG_DIR=$work/config

failures=0
status=
out=

owner() {
  as_owner psql -X -w -q -v ON_ERROR_STOP=1 -h "$db_host" -p "$db_port" -U "$admin_user" -d "$db_name" "$@"
}
run() {
  out=$("$@" < /dev/null 2>&1)
  status=$?
}
# check NAME CONDITION...: reports CONDITION, a test command, as passed or failed.
check() {
  local name=$1
  shift
  if "$@"; then
    printf 'ok    %s\n' "$name"
  else
    printf 'FAIL  %s\n' "$name"
    printf '      %s\n' "${out//$'\n'/$'\n'      }"
    failures=$((failures + 1))
  fi
}
says() { grep -qF -- "$1" <<< "$out"; }
is() { [[ $1 == "$2" ]] || { printf '      %s, not %s\n' "${1:-nothing}" "$2"; return 1; }; }
dumps() { find "$work/dumps" -name '*.dump' 2> /dev/null | wc -l; }
# all: the schema's listing, and every row of the tables upgrade/rows.sql fills.
all() {
  owner -f "$root/tests/db/upgrade/listing.sql"
  owner -At -c 'TABLE accounts' -c 'TABLE conversations' -c 'TABLE messages' -c 'TABLE settings' -c 'TABLE migrations'
}

restore=$root/install/restore_database.sh
"$root/install/build_schema.sh" --rebuild --confirm-db "$db_name" > /dev/null || exit 1
owner -f "$root/tests/db/upgrade/rows.sql"
rm -rf -- "$work/dumps"
before=$(all)
run "$root/install/dump_database.sh"
check "a dump says where it is" says "Dumped $db_name to $work/dumps/"
dump=${out##* to }
check "  and only this user may read it" is "$(stat -c %a -- "$dump")" 600

owner -c "CREATE TABLE later (account_id text REFERENCES accounts)" -c "UPDATE messages SET content = 'changed'" \
  -c "ALTER TABLE conversations DROP COLUMN title CASCADE" -c "INSERT INTO migrations (version) VALUES ('99.0.0')" 2> /dev/null
changed=$(all)
run "$root/install/migrate.sh" --newer
check "migrate.sh --newer names what this version does not know" is "$out" 99.0.0

run "$restore" "$dump"
check "no terminal and no name: stops" is "$status" 1
run "$restore" "$dump" --confirm-db other
check "another name: stops" says "'other' is not $db_name"
run "$restore" "$work/none" --confirm-db "$db_name"
check "a dump that is not there: stops" says "cannot read"
head -c 3000 "$dump" > "$work/short.dump"
run "$restore" "$work/short.dump" --confirm-db "$db_name"
check "a damaged dump: stops" is "$status" 1
size=$(stat -c %s -- "$dump")
head -c $((size - 2000)) "$dump" > "$work/cut.dump"
run "$restore" "$work/cut.dump" --confirm-db "$db_name"
check "a dump without its end: stops" is "$status" 1
as_owner pg_dump -w -Fc -t settings -h "$db_host" -p "$db_port" -U "$admin_user" -d "$db_name" -f "$work/other.dump"
run "$restore" "$work/other.dump" --confirm-db "$db_name"
check "a dump of something else: stops" says "is not a dump of LMconman's database"
check "after all of them, the database is as it was" is "$(md5sum <<< "$(all)")" "$(md5sum <<< "$changed")"

count=$(dumps)
run "$restore" "$dump" --confirm-db "$db_name"
check "restored" is "$status" 0
check "  after a dump of what was there" is "$(dumps)" "$((count + 1))"
check "  the schema, the grants and every row are as in the dump" is "$(md5sum <<< "$(all)")" "$(md5sum <<< "$before")"
check "  and the app role can use it" is "$(PGPASSWORD=$app_password psql -X -w -At -h "$db_host" -p "$db_port" \
  -U "$app_user" -d "$db_name" -c 'SELECT sign_up_open()')" t
run "$restore" "$dump" --confirm-db "$db_name" --no-dump
check "with --no-dump: restored" is "$status" 0
check "  with no other dump" is "$(dumps)" "$((count + 1))"

printf '%d failed\n' "$failures"
(( failures == 0 ))
