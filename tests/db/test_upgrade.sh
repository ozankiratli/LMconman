#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_settings
# Tests that a database of every released version ends as a new one of this tree
# does, after install/migrate.sh. For each release's tag, v0.0.1 and on, it
# builds that release's schema, puts rows in it, applies this tree's migrations,
# and compares the schema with a new one's, and the rows with what they were.
#
#   LMCONMAN_CONFIG_DIR=.tmp/scratch/config tests/db/test_upgrade.sh [REF...]
#
# With REFs, it starts from those commits instead. It rebuilds the schema of the
# database that configuration names, and refuses to run without
# LMCONMAN_CONFIG_DIR, or with it naming config/. The dumps go into a temporary
# folder. With no release yet, it says so, and that is not a failure.

set -uo pipefail

# shellcheck source=tests/database.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/../database.sh"
read_settings db_host=db.host db_port=db.port db_name=db.dbname \
  admin_user=owner.user app_user=db.user admin_password=owner.password
here=$root/tests/db/upgrade
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

owner() {
  as_owner psql -X -w -q -h "$db_host" -p "$db_port" -U "$admin_user" -d "$db_name" -v ON_ERROR_STOP=1 "$@"
}

# build TREE MIGRATIONS: builds and seeds the schema of TREE.
build() {
  owner -1 -v app_user="$app_user" -v allow_auto_signup=true -v migrations="$2" \
    -c 'SET client_min_messages = warning' -f "$1/db/build_schema.sql" -f "$1/db/seed.sql" > /dev/null
}

listing() { owner -f "$here/listing.sql"; }
rows() { owner -At -c "SELECT a.username, c.title, m.role, m.content FROM accounts a JOIN conversations c USING (account_id) JOIN messages m USING (conversation_id)"; }

# The same configuration, with its dumps in the temporary folder.
mkdir -m 700 "$work/config"
"$python" -I - "$config" "$work/config/config.yml" "$work/dumps" <<'EOF' || exit 1
import sys, yaml
settings = yaml.safe_load(open(sys.argv[1]))
settings["db"]["backup_path"] = sys.argv[3]
yaml.safe_dump(settings, open(sys.argv[2], "w"))
EOF
[[ ! -e $env_file ]] || cp -- "$env_file" "$work/config/.env"

if (( $# > 0 )); then
  from=("$@")
else
  mapfile -t from < <(git -C "$root" tag --list 'v[0-9]*' --sort=v:refname)
fi
if (( ${#from[@]} == 0 )); then
  echo "There is no release yet, so there is nothing to upgrade from."
  exit 0
fi

versions=$(migration_versions) || exit 1
build "$root" "${versions//$'\n'/,}" || exit 1
listing > "$work/new" || exit 1
[[ -s $work/new ]] || { echo "the listing of the new schema is empty" >&2; exit 1; }

failures=0
for ref in "${from[@]}"; do
  tree=$work/tree-${ref//\//-}
  mkdir -- "$tree"
  git -C "$root" archive "$ref" db | tar -C "$tree" -xf - || exit 1
  theirs=$(find "$tree/db/migrations" -name '*.sql' -printf '%f\n' 2> /dev/null | sed 's/\.sql$//' | paste -sd,)
  build "$tree" "$theirs" && owner -1 -f "$here/rows.sql" || exit 1
  before=$(rows)
  if ! LMCONMAN_CONFIG_DIR=$work/config "$root/install/migrate.sh" > "$work/said" 2>&1; then
    printf 'FAIL  from %s: the migrations do not apply\n' "$ref"
    sed 's/^/      /' "$work/said"
    failures=$((failures + 1))
    continue
  fi
  if listing | diff "$work/new" - > "$work/differs"; then
    printf 'ok    from %s: the schema of a new database\n' "$ref"
  else
    printf 'FAIL  from %s: the schema differs from a new one (<), as upgraded (>)\n' "$ref"
    sed 's/^/      /' "$work/differs"
    failures=$((failures + 1))
  fi
  if [[ -n $before && $(rows) == "$before" ]]; then
    printf 'ok    from %s: what was in it is there\n' "$ref"
  else
    printf 'FAIL  from %s: what was in it has changed\n' "$ref"
    failures=$((failures + 1))
  fi
done
printf '%d failed\n' "$failures"
(( failures == 0 ))
