#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_settings
# Builds LMconman's schema and seeds it, as the owner role.
#
#   install/build_schema.sh --rebuild [--confirm-db NAME]
#       Drops everything in the schema public of LMconman's database, builds it
#       again from db/build_schema.sql, and seeds it from db/seed.sql.
#   install/build_schema.sh --new
#       Builds the schema and seeds it in a database that has no tables, and
#       stops when it has any. It asks nothing and makes no dump.
#   install/build_schema.sh --seed
#       Seeds the schema from db/seed.sql, leaving every row already there as it
#       is; safe to run any number of times.
#
# A rebuild first says what it is about to destroy, and dumps the database into
# db.backup_path, or <storage.root_path>/db/backups/ when that is not set; if the
# dump fails, it stops. Then it asks for the database's name, or takes it from
# --confirm-db, and stops unless the name matches. The build and the seeding run
# in one transaction, so a failure leaves the schema as it was.
#
# The configuration is config/, or the folder LMCONMAN_CONFIG_DIR names. It
# connects to db.host and db.port, to db.dbname, as the role
# LMCONMAN_DB_ADMINUSER with the password LMCONMAN_DB_ADMINPW, both from the
# configuration's .env. Seeding takes the starting value of self sign-up from
# auth.allow_auto_signup.

set -euo pipefail
umask 077
# shellcheck source=install/common.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

usage() {
  printf 'usage: %s --rebuild [--confirm-db NAME] | --new | --seed\n' "$(basename -- "$0")" >&2
  exit 2
}

mode=
confirm=
while (( $# )); do
  case $1 in
    --rebuild|--new|--seed) [[ -z $mode ]] || usage; mode=${1#--} ;;
    --confirm-db) (( $# >= 2 )) || usage; confirm=$2; shift ;;
    --confirm-db=*) confirm=${1#*=} ;;
    *) usage ;;
  esac
  shift
done
[[ -n $mode ]] || usage

read_database
versions=$(migration_versions) || fail "nothing was changed"

# run_sql FILE...: runs the files in one transaction, stopping at the first
# error.
run_sql() {
  local -a files=()
  local file
  for file; do
    files+=(-f "$root/db/$file")
  done
  as_owner psql -X -w -q -1 -v ON_ERROR_STOP=1 -v app_user="$app_user" \
    -v allow_auto_signup="$allow_auto_signup" -v migrations="${versions//$'\n'/,}" "${connection[@]}" \
    -c 'SET client_min_messages = warning' "${files[@]}"
}

if [[ $mode == seed ]]; then
  run_sql seed.sql
  printf 'Seeded %s.\n' "$db_name"
  exit 0
fi

tables=$(as_owner psql -X -w -At "${connection[@]}" \
  -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'") ||
  fail "cannot connect to $db_name on $db_host:$db_port as $admin_user"
if [[ $mode == new ]]; then
  [[ $tables == 0 ]] || fail "$db_name already has $tables tables, so nothing was changed"
  run_sql build_schema.sql seed.sql
  printf 'Built and seeded the schema of %s.\n' "$db_name"
  exit 0
fi

printf 'This destroys everything in the schema public of %s on %s:%s and builds it again. Tables there now: %s.\n' \
  "$db_name" "$db_host" "$db_port" "$tables"

dump_database
confirm_name "$confirm"

run_sql build_schema.sql seed.sql
printf 'Rebuilt and seeded the schema of %s.\n' "$db_name"
