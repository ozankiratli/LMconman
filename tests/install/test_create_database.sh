#!/usr/bin/env bash
# Tests install/create_database.sh without PostgreSQL. Each case writes a
# configuration into a temporary folder, runs the script on it through
# LMCONMAN_CONFIG_DIR with a stand-in psql that records its arguments and the
# two password variables, and checks what reached psql or why the script
# stopped. Every password is made up.
#
#   tests/install/test_create_database.sh

set -uo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
cat > "$work/bin/psql" <<'EOF'
#!/usr/bin/env bash
{
  printf 'ARG %s\n' "$@"
  printf 'ADMINPW %s\n' "${LMCONMAN_DB_ADMINPW-UNSET}"
  printf 'APPPW %s\n' "${LMCONMAN_DB_PASSWORD-UNSET}"
} > "$PSQL_RECORD"
EOF
chmod +x "$work/bin/psql"

failures=0
status=
record=
stderr=

# config NAME DBNAME PASSWORD: writes a config.yml for case NAME, each value as
# YAML text. It names an owner too, which the script must never use.
config() {
  mkdir -p "$work/$1"
  cat > "$work/$1/config.yml" <<EOF
db:
  host: 127.0.0.1
  port: 5432
  dbname: $2
  adminuser: yml-admin
  adminpw: yml-admin
  user: test_app
  password: $3
EOF
}

# env_file NAME LINE...: writes case NAME's .env.
env_file() {
  local name=$1
  shift
  printf '%s\n' "$@" > "$work/$name/.env"
}

# run NAME: runs the script on case NAME's folder.
run() {
  rm -f "$work/record"
  PATH="$work/bin:$PATH" PSQL_RECORD="$work/record" LMCONMAN_CONFIG_DIR="$work/$1" \
    "$root/install/create_database.sh" -U postgres 2> "$work/stderr" > /dev/null
  status=$?
  record=$(cat "$work/record" 2> /dev/null || true)
  stderr=$(cat "$work/stderr")
}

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

has_line() { grep -qxF -- "$2" <<< "$1"; }
has_text() { grep -qF -- "$2" <<< "$1"; }
called() { [[ $status == 0 && -n $record ]]; }
stopped() { [[ $status != 0 && -z $record ]]; }

config full test_db "'made-up \"app\" \$x \\ y'"
env_file full LMCONMAN_DB_ADMINUSER=test_admin "LMCONMAN_DB_ADMINPW='made-up \"admin\" \$x \\ y'"
run full
check "the owner from .env and the app role from config.yml: psql is called" called
# shellcheck disable=SC2016  # the dollar sign is part of the password
check "  admin password intact" has_line "$record" 'ADMINPW made-up "admin" $x \ y'
# shellcheck disable=SC2016  # the dollar sign is part of the password
check "  app password intact" has_line "$record" 'APPPW made-up "app" $x \ y'
check "  names passed" has_line "$record" 'ARG admin_user=test_admin'
check "  psql's own options passed on" has_line "$record" 'ARG postgres'

config env_app test_db '""'
env_file env_app LMCONMAN_DB_ADMINUSER=test_admin LMCONMAN_DB_ADMINPW=env-admin LMCONMAN_DB_PASSWORD=env-app
run env_app
check "an app password left empty in config.yml comes from .env" has_line "$record" 'APPPW env-app'

config yml_owner test_db made-up-app
run yml_owner
check "an owner in config.yml alone, no .env: stops" stopped
check "  names the owner's name" has_text "$stderr" LMCONMAN_DB_ADMINUSER
check "  names the owner's password" has_text "$stderr" LMCONMAN_DB_ADMINPW

config no_admin_name test_db made-up-app
env_file no_admin_name LMCONMAN_DB_ADMINPW=env-admin
run no_admin_name
check ".env lacks the owner's name: stops" stopped
only_admin_name_named() { has_text "$stderr" LMCONMAN_DB_ADMINUSER && ! has_text "$stderr" LMCONMAN_DB_ADMINPW; }
check "  names only that one" only_admin_name_named

config no_app_pw test_db '""'
env_file no_app_pw LMCONMAN_DB_ADMINUSER=test_admin LMCONMAN_DB_ADMINPW=env-admin
run no_app_pw
check "no app password: stops" stopped
only_app_password_named() { ! has_text "$stderr" LMCONMAN_DB_ADMIN && has_text "$stderr" db.password; }
check "  names only that one" only_app_password_named

config locked test_db made-up-app
env_file locked LMCONMAN_DB_ADMINUSER=test_admin LMCONMAN_DB_ADMINPW=env-admin
chmod 0 "$work/locked/.env"
run locked
check "a .env this user may not read: stops" stopped
check "  says it may not read it" has_text "$stderr" 'may not read'

config noname '""' made-up-app
env_file noname LMCONMAN_DB_ADMINUSER=test_admin LMCONMAN_DB_ADMINPW=env-admin
run noname
check "empty dbname: stops" stopped
check "  names it" has_text "$stderr" 'db.dbname'

mkdir -p "$work/noconfig"
run noconfig
check "no config.yml: stops" stopped
check "  says it cannot read it" has_text "$stderr" 'cannot read'

mkdir -p "$work/badyaml"
printf 'db: [unclosed\n' > "$work/badyaml/config.yml"
run badyaml
check "config.yml that is not YAML: stops" stopped

config shellenv test_db '""'
LMCONMAN_DB_ADMINUSER=shell-admin LMCONMAN_DB_ADMINPW=shell-admin LMCONMAN_DB_PASSWORD=shell-app run shellenv
check "passwords only in the calling shell: stops" stopped

mkdir -p "$work/template"
sed 's/^  password: ""$/  password: tpl-app/' "$root/config.yml.template" > "$work/template/config.yml"
sed 's/^LMCONMAN_DB_ADMINPW=$/LMCONMAN_DB_ADMINPW=tpl-admin/' "$root/.env.template" > "$work/template/.env"
run template
check "the templates, filled: psql is called" called
check "  with the default names" has_line "$record" 'ARG db_name=lmcm_db'
check "  the owner's too" has_line "$record" 'ARG admin_user=lmcm_db_admin'
check "  the owner's password from .env" has_line "$record" 'ADMINPW tpl-admin'
check "  and the app role's from config.yml" has_line "$record" 'APPPW tpl-app'

printf '%d failed\n' "$failures"
(( failures == 0 ))
