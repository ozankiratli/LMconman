#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_database
# Puts LMconman's database back to what it was in a dump that LMconman's scripts
# made, as the owner role. Everything written since that dump is lost.
#
#   install/restore_database.sh DUMP [--confirm-db NAME] [--no-dump]
#
# Stop LMconman first. It dumps the database as it is, unless told --no-dump, and
# asks for the database's name, or takes it from --confirm-db. The restore is one
# transaction, so a failure leaves the database as it was. People's files are not
# in a dump, and stay as they are.
#
# The configuration is config/, or the folder LMCONMAN_CONFIG_DIR names. It
# connects as install/build_schema.sh does.

set -euo pipefail
umask 077
# shellcheck source=install/common.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

usage() {
  printf 'usage: %s DUMP [--confirm-db NAME] [--no-dump]\n' "$(basename -- "$0")" >&2
  exit 2
}

dump=
confirm=
no_dump=
while (( $# )); do
  case $1 in
    --confirm-db) (( $# >= 2 )) || usage; confirm=$2; shift ;;
    --no-dump) no_dump=1 ;;
    -*) usage ;;
    *) [[ -z $dump ]] || usage; dump=$1 ;;
  esac
  shift
done
[[ -n $dump ]] || usage

read_database
[[ -r $dump ]] || fail "cannot read $dump as $(id -un)"
holds=$(pg_restore -l -- "$dump") || fail "$dump is not a dump, or is damaged; nothing was changed"
grep -q ' TABLE DATA public accounts ' <<< "$holds" || fail "$dump is not a dump of LMconman's database; nothing was changed"
makes_schema=$(pg_restore -s -f - -- "$dump" | grep -c '^CREATE SCHEMA public;' || true)

[[ -n $confirm ]] || printf 'This puts %s on %s:%s back to what it was in %s. What was written since is lost.\n' \
  "$db_name" "$db_host" "$db_port" "$dump"
confirm_name "$confirm"
[[ -n $no_dump ]] || dump_database

# restoring: prints the SQL of the restore, which commits only once the whole dump
# has been read.
restoring() {
  echo 'BEGIN; SET LOCAL client_min_messages = warning; DROP SCHEMA public CASCADE;'
  # pg_dump leaves out the making of the schema public where it was made anew.
  (( makes_schema > 0 )) || echo 'CREATE SCHEMA public;'
  pg_restore -f - -- "$dump" || return 1
  echo 'COMMIT;'
}
restoring | as_owner psql -X -w -q -v ON_ERROR_STOP=1 "${connection[@]}" > /dev/null ||
  fail "the restore failed, and $db_name is as it was"
printf 'Restored %s from %s\n' "$db_name" "$dump"
