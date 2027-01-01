# shellcheck shell=bash
# Shared by the scripts in install/, which source it: finds the configuration
# and reads settings from it through lib/lmcm/config.py. Sets root, config_dir,
# config, env_file and python.
#
# The configuration folder is config/, or the folder LMCONMAN_CONFIG_DIR names.

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
config_dir=${LMCONMAN_CONFIG_DIR:-$root/config}
config=$config_dir/config.yml
# shellcheck disable=SC2034  # used by the scripts that source this file
env_file=$config_dir/.env
python=$root/.venv/bin/python

# fail MESSAGE: prints MESSAGE under the running script's name and exits.
fail() {
  printf '%s: %s\n' "$(basename -- "$0")" "$1" >&2
  exit 1
}

# migration_versions: prints the version of every file in db/migrations/, the
# oldest first, a prerelease such as 0.0.2-beta1 before its release, and fails on
# a file not named by a version.
migration_versions() {
  local file version
  local -a found=()
  for file in "$root"/db/migrations/*.sql; do
    [[ -e $file ]] || continue
    version=$(basename -- "$file" .sql)
    [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?$ ]] ||
      { printf '%s is not named by a version\n' "$file" >&2; return 1; }
    found+=("${version/-/\~}")
  done
  (( ${#found[@]} == 0 )) || printf '%s\n' "${found[@]}" | sort -V | tr '~' '-'
}

# read_database: reads the settings of the database, as its owner uses it, and
# stops when one is missing or cannot be used. Sets db_host, db_port, db_name,
# admin_user, app_user, admin_password, allow_auto_signup, backups, the folder of
# the dumps, and connection, the options with which PostgreSQL's clients reach
# the database as its owner.
read_database() {
  local storage_root backup_path
  read_settings db_host=db.host db_port=db.port db_name=db.dbname \
    admin_user=owner.user app_user=db.user admin_password=owner.password \
    storage_root=storage.root_path backup_path=db.backup_path \
    allow_auto_signup=auth.allow_auto_signup
  require \
    "db_host=db.host in $config" \
    "db_port=db.port in $config" \
    "db_name=db.dbname in $config" \
    "admin_user=LMCONMAN_DB_ADMINUSER in $env_file" \
    "app_user=db.user in $config" \
    "admin_password=LMCONMAN_DB_ADMINPW in $env_file" \
    "storage_root=storage.root_path in $config" \
    "allow_auto_signup=auth.allow_auto_signup in $config"
  # shellcheck disable=SC2154  # set by read_settings
  [[ $allow_auto_signup == true || $allow_auto_signup == false ]] ||
    fail "auth.allow_auto_signup in $config must be true or false"
  [[ -z $backup_path || $backup_path == /* ]] ||
    fail "db.backup_path in $config must be a full path, starting with /"
  backups=${backup_path:-$storage_root/db/backups}
  # shellcheck disable=SC2154  # set by read_settings
  connection=(-h "$db_host" -p "$db_port" -U "$admin_user" -d "$db_name")
}

# confirm_name GIVEN: stops unless GIVEN, or what is typed when GIVEN is empty, is
# the database's name.
confirm_name() {
  local given=$1
  if [[ -z $given ]]; then
    [[ -t 0 ]] || fail "not run from a terminal, so give the database's name with --confirm-db; nothing was changed"
    read -r -p "Type the database's name, $db_name, to go on: " given
  fi
  [[ $given == "$db_name" ]] || fail "'$given' is not $db_name, so nothing was changed"
}

# as_owner COMMAND ARGS...: runs a PostgreSQL client with the password in
# admin_password.
as_owner() {
  # shellcheck disable=SC2154  # set by read_settings
  PGPASSWORD=$admin_password "$@"
}

# dump_database: dumps the database into a new file in its folder of dumps, and
# says where; stops if it cannot. read_database comes before it.
dump_database() {
  local dump
  mkdir -p -- "$backups" || fail "cannot make $backups"
  dump=$(mktemp --suffix=.dump "$backups/$db_name-$(date +%Y%m%d-%H%M%S)-XXXXXX") ||
    fail "the dump failed: cannot write into $backups, so nothing was changed"
  if ! as_owner pg_dump -w -Fc -f "$dump" "${connection[@]}"; then
    rm -f -- "$dump"
    fail "the dump failed, so nothing was changed"
  fi
  printf 'Dumped %s to %s\n' "$db_name" "$dump"
}

[[ -r $config ]] || fail "cannot read $config as $(id -un): it is missing, or this user cannot read it"
[[ -x $python ]] || fail "$python not found; create .venv first"

# read_settings VAR=section.key ...: sets each VAR to that setting's value, or
# to "" when it is not set, as lib/lmcm/config.py reads it: a secret left empty
# in config.yml comes from .env, and owner.user and owner.password, the database
# owner's, come from .env alone. A boolean reads as true or false.
read_settings() {
  local assignments
  assignments=$(LMCONMAN_CONFIG_DIR=$config_dir "$python" -I "$root/lib/lmcm/config.py" "$@") || exit 1
  eval "$assignments"
}

# require VAR=description ...: stops, naming every description whose VAR is
# empty.
require() {
  local spec var
  local -a missing=()
  for spec; do
    var=${spec%%=*}
    [[ -n ${!var} ]] || missing+=("${spec#*=}")
  done
  (( ${#missing[@]} == 0 )) && return 0
  printf '%s: empty or not set: %s\n' "$(basename -- "$0")" "${missing[@]}" >&2
  exit 1
}
