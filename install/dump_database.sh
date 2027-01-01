#!/usr/bin/env bash
# Dumps LMconman's database, as the owner role, into a new file in db.backup_path,
# or <storage.root_path>/db/backups/ when that is not set, and says where. It
# changes nothing, and LMconman may be running. The dump is readable by the user
# who made it alone; install/restore_database.sh restores it.
#
#   install/dump_database.sh
#
# The configuration is config/, or the folder LMCONMAN_CONFIG_DIR names. It
# connects as install/build_schema.sh does.

set -euo pipefail
umask 077
# shellcheck source=install/common.sh
. "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

(( $# == 0 )) || { printf 'usage: %s\n' "$(basename -- "$0")" >&2; exit 2; }
read_database
dump_database
