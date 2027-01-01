#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_database
# Brings LMconman's database to this version of LMconman, as the owner role, by
# applying every migration in db/migrations/ it does not have yet, the oldest
# version first.
#
#   install/migrate.sh             applies them
#   install/migrate.sh --no-dump   the same, without dumping the database first
#   install/migrate.sh --pending   prints the versions it would apply, and
#                                  changes nothing
#   install/migrate.sh --newer     prints the versions the database has and this
#                                  LMconman does not know, and changes nothing
#
# Stop LMconman first. When there is something to apply, it dumps the database
# into db.backup_path, or <storage.root_path>/db/backups/ when that is not set;
# if the dump fails, it stops. The migrations, the seeding of what a new version
# adds, and the record of what was applied are one transaction, so a failure
# leaves the database as it was. It stops, too, at a database with a migration
# this version does not know, which a newer LMconman made.
#
# The configuration is config/, or the folder LMCONMAN_CONFIG_DIR names. It
# connects as install/build_schema.sh does.

set -euo pipefail
umask 077
# shellcheck source=install/common.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

mode=apply
case $#:${1:-} in
  0:) ;;
  1:--no-dump|1:--pending|1:--newer) mode=${1#--} ;;
  *) printf 'usage: %s [--no-dump | --pending | --newer]\n' "$(basename -- "$0")" >&2; exit 2 ;;
esac

read_database

# ask QUERY: prints QUERY's answer, unaligned.
ask() {
  as_owner psql -X -w -At "${connection[@]}" -c "$1"
}

known=$(migration_versions) || fail "nothing was changed"
state=$(ask "SELECT to_regclass('public.accounts') IS NOT NULL, to_regclass('public.migrations') IS NOT NULL") ||
  fail "cannot connect to $db_name on $db_host:$db_port as $admin_user"
[[ $state == t\|* ]] || fail "$db_name has no schema of LMconman's; build it with install/build_schema.sh"
applied=
if [[ $state == t\|t ]]; then
  applied=$(ask 'SELECT version FROM migrations')
fi

newer=$(grep -vxF -f <(printf '%s\n' "$known") <<< "$applied" | grep . | paste -sd' ' || true)
if [[ $mode == newer ]]; then
  [[ -z $newer ]] || printf '%s\n' "$newer"
  exit 0
fi
[[ -z $newer ]] ||
  fail "$db_name has migrations this version of LMconman does not know: $newer. It belongs to a newer one; nothing was changed"

pending=()
while IFS= read -r version; do
  [[ -z $version ]] || grep -qxF -- "$version" <<< "$applied" || pending+=("$version")
done <<< "$known"

if [[ $mode == pending ]]; then
  (( ${#pending[@]} == 0 )) || printf '%s\n' "${pending[@]}"
  exit 0
fi

steps=(-c 'SET client_min_messages = warning' -f "$root/db/migrations.sql")
for version in "${pending[@]}"; do
  file=$root/db/migrations/$version.sql
  ! grep -niE '^[[:space:]]*(begin|commit|rollback|abort|start[[:space:]]+transaction)\b[^;]*;' -- "$file" >&2 ||
    fail "$file begins or ends a transaction in the lines above; nothing was changed"
  steps+=(-f "$file" -c "INSERT INTO migrations (version) VALUES ('$version')")
done
steps+=(-f "$root/db/seed.sql" -c 'REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC')

if (( ${#pending[@]} > 0 )); then
  printf 'To apply to %s: %s\n' "$db_name" "${pending[*]}"
  [[ $mode == no-dump ]] || dump_database
fi
as_owner psql -X -w -q -1 -v ON_ERROR_STOP=1 -v app_user="$app_user" \
  -v allow_auto_signup="$allow_auto_signup" "${connection[@]}" "${steps[@]}" > /dev/null ||
  fail "a migration failed, and $db_name is as it was"
if (( ${#pending[@]} > 0 )); then
  printf 'Applied to %s: %s\n' "$db_name" "${pending[*]}"
else
  printf '%s has every migration.\n' "$db_name"
fi
