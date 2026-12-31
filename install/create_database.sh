#!/usr/bin/env bash
# shellcheck disable=SC2154  # the settings' variables are set by read_settings
# Creates LMconman's database and its two roles, empty, by running
# db/create_database.sql with the names and passwords from the configuration.
#
# Run as a user who can read the configuration, with psql's options for
# connecting as a PostgreSQL superuser, for example:
#
#   install/create_database.sh -U postgres
#
# With --system-user NAME first, psql runs as that user of this machine, which
# only root can have it do.
#
# The configuration is config/, or the folder LMCONMAN_CONFIG_DIR names. The
# database's name and the app role's name and password are db.dbname, db.user and
# db.password in its config.yml. The owner role's name and password are
# LMCONMAN_DB_ADMINUSER and LMCONMAN_DB_ADMINPW in its .env. No value is printed.

set -euo pipefail
# shellcheck source=install/common.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

run_as=()
if [[ ${1:-} == --system-user ]]; then
  (( $# >= 2 )) || fail "--system-user needs a name"
  run_as=(runuser -u "$2" --)
  shift 2
fi

read_settings db_name=db.dbname admin_user=owner.user app_user=db.user \
  admin_password=owner.password app_password=db.password
require \
  "db_name=db.dbname in $config" \
  "admin_user=LMCONMAN_DB_ADMINUSER in $env_file" \
  "app_user=db.user in $config" \
  "admin_password=LMCONMAN_DB_ADMINPW in $env_file" \
  "app_password=db.password in $config"

LMCONMAN_DB_ADMINPW=$admin_password LMCONMAN_DB_PASSWORD=$app_password \
  "${run_as[@]}" psql -v ON_ERROR_STOP=1 \
    -v admin_user="$admin_user" -v app_user="$app_user" -v db_name="$db_name" \
    "$@" -f "$root/db/create_database.sql"
