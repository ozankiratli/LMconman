#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_settings
# Tests install/migrate.sh, with migrations made up for the purpose in a copy of
# the scripts and the schema, against a real database: the one named by the
# configuration in LMCONMAN_CONFIG_DIR, whose schema it destroys. It refuses to
# run without LMCONMAN_CONFIG_DIR, or with it naming config/.
#
#   LMCONMAN_CONFIG_DIR=.tmp/scratch/config tests/install/test_migrate.sh

set -uo pipefail

# shellcheck source=tests/database.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/../database.sh"
read_settings db_host=db.host db_port=db.port db_name=db.dbname \
  admin_user=owner.user app_user=db.user admin_password=owner.password
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

failures=0
status=
out=

# sql QUERY: runs QUERY as the owner role and prints the result unaligned.
sql() {
  as_owner psql -X -w -At -h "$db_host" -p "$db_port" -U "$admin_user" -d "$db_name" -c "$1"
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
dumps() { find "$work/dumps" -name '*.dump' -size +0 2> /dev/null | wc -l; }
recorded() { sql "SELECT string_agg(version, ' ' ORDER BY applied_at, version) FROM migrations"; }
order_of() { sql "SELECT string_agg(version, ' ' ORDER BY n) FROM test_order"; }
migration() { cat > "$tree/db/migrations/$1.sql"; }

tree=$work/tree
mkdir -p "$tree/lib" "$work/config"
cp -r "$root/install" "$root/db" "$tree/"
cp -r "$root/lib/lmcm" "$tree/lib/"
ln -s "$root/.venv" "$tree/.venv"
rm -f -- "$tree"/db/migrations/*.sql
"$python" -I - "$config" "$work/config/config.yml" "$work/dumps" <<'EOF' || exit 1
import sys, yaml
settings = yaml.safe_load(open(sys.argv[1]))
settings["db"]["backup_path"] = sys.argv[3]
yaml.safe_dump(settings, open(sys.argv[2], "w"))
EOF
[[ ! -e $env_file ]] || cp -- "$env_file" "$work/config/.env"
export LMCONMAN_CONFIG_DIR=$work/config
migrate=$tree/install/migrate.sh

echo "A database of the first version, with nothing to apply"
"$tree/install/build_schema.sh" --rebuild --confirm-db "$db_name" > /dev/null || exit 1
rm -rf -- "$work/dumps"
run "$migrate" --nonsense
check "an unknown option: usage, status 2" is "$status" 2
run "$migrate"
check "nothing to apply: says so" says "has every migration"
check "  and makes no dump" is "$(dumps)" 0

echo "Versions skipped"
migration 0.0.2 <<'EOF'
CREATE TABLE test_order (n bigint GENERATED ALWAYS AS IDENTITY, version text);
CREATE TABLE test_kept (old_name text);
INSERT INTO test_kept VALUES ('kept');
INSERT INTO test_order (version) VALUES ('0.0.2');
CREATE FUNCTION test_new() RETURNS int LANGUAGE sql AS 'SELECT 1';
GRANT EXECUTE ON FUNCTION test_new() TO :"app_user";
EOF
migration 0.0.10 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.10');
ALTER TABLE test_kept RENAME new_name TO newest_name;
EOF
migration 0.0.3-beta1 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.3-beta1');
EOF
migration 0.0.3 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.3');
ALTER TABLE test_kept RENAME old_name TO new_name;
EOF
run "$migrate" --pending
check "--pending lists them, the oldest first" is "$(paste -sd' ' <<< "$out")" "0.0.2 0.0.3-beta1 0.0.3 0.0.10"
check "  and changes nothing" is "$(sql "SELECT to_regclass('test_order') IS NULL")" t
run "$migrate"
check "from the first version to the last: applies them" is "$status" 0
check "  each once, in order" is "$(order_of)" "0.0.2 0.0.3-beta1 0.0.3 0.0.10"
check "  records them" is "$(recorded)" "0.0.10 0.0.2 0.0.3 0.0.3-beta1"
check "  after one dump" is "$(dumps)" 1
check "  what was in a column renamed twice is there" is "$(sql 'SELECT newest_name FROM test_kept')" kept
check "  a new function is the app role's" is "$(sql "SELECT has_function_privilege('$app_user', 'test_new()', 'EXECUTE')")" t
check "  and not everyone's" is "$(sql "SELECT count(*) FROM pg_proc, aclexplode(proacl) a WHERE proname = 'test_new' AND a.grantee = 0")" 0
run "$migrate"
check "run again: nothing to apply" says "has every migration"
check "  and nothing applied twice" is "$(order_of)" "0.0.2 0.0.3-beta1 0.0.3 0.0.10"

migration 0.0.4 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.4');
EOF
migration 0.0.11 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.11');
EOF
run "$migrate"
check "one missing from the middle, and a new one: applies those two alone" is "$(order_of)" \
  "0.0.2 0.0.3-beta1 0.0.3 0.0.10 0.0.4 0.0.11"

echo "What stops it"
migration 0.0.12 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.12');
EOF
migration 0.0.13 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.13');
SELECT no_such_function();
EOF
before=$(dumps)
run "$migrate"
check "the second of two fails: stops" is "$status" 1
check "  says the database is as it was" says "is as it was"
check "  the first is undone too" is "$(sql "SELECT count(*) FROM test_order WHERE version IN ('0.0.12', '0.0.13')")" 0
check "  neither is recorded" is "$(sql "SELECT count(*) FROM migrations WHERE version IN ('0.0.12', '0.0.13')")" 0
check "  and the dump is there" is "$(dumps)" "$((before + 1))"
migration 0.0.13 <<'EOF'
INSERT INTO test_order (version) VALUES ('0.0.13');
COMMIT;
EOF
run "$migrate"
check "one that ends the transaction: refused" says "begins or ends a transaction"
check "  before anything is applied" is "$(sql "SELECT count(*) FROM test_order WHERE version = '0.0.12'")" 0
migration 0.0.13 <<'EOF'
DO $$
BEGIN
  INSERT INTO test_order (version) VALUES ('0.0.13');
END
$$;
EOF
run "$migrate"
check "  but not one with a block of its own" is "$status" 0
migration not-a-version < /dev/null
run "$migrate"
check "a file not named by a version: stops" is "$status" 1
check "  names it" says "not-a-version.sql is not named by a version"
rm -- "$tree/db/migrations/not-a-version.sql"
mv -- "$tree/db/migrations/0.0.13.sql" "$work/"
run "$migrate"
check "a database of a newer version: stops" is "$status" 1
check "  names what it does not know" says "does not know: 0.0.13"
mv -- "$work/0.0.13.sql" "$tree/db/migrations/"

echo "New databases, and one from before migrations were recorded"
"$tree/install/build_schema.sh" --rebuild --confirm-db "$db_name" > /dev/null
check "a new database has them all recorded" is "$(sql 'SELECT count(*) FROM migrations')" 8
run "$migrate" --pending
check "  and none to apply" is "$out" ""
sql 'DROP FUNCTION applied_migrations(); DROP TABLE migrations' > /dev/null
run "$migrate"
check "one that never recorded any gets them all" is "$(order_of)" \
  "0.0.2 0.0.3-beta1 0.0.3 0.0.4 0.0.10 0.0.11 0.0.12 0.0.13"
sql "DELETE FROM settings WHERE key = 'allow_own_servers'" > /dev/null
run "$migrate"
check "a setting the version brings is added" is "$(sql "SELECT count(*) FROM settings WHERE key = 'allow_own_servers'")" 1
sql 'SET client_min_messages = warning; DROP SCHEMA public CASCADE; CREATE SCHEMA public' > /dev/null
run "$migrate"
check "an empty database: stops, and says how to build it" says "build_schema.sh"

LMCONMAN_CONFIG_DIR=$work/config "$root/install/build_schema.sh" --new > /dev/null
printf '%d failed\n' "$failures"
(( failures == 0 ))
