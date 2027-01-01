#!/usr/bin/env bash
# Updates the LMconman that install/install.sh installed to the version of the
# copy this script is in, whatever version is installed, or goes back to the one
# before the last update. It is run by lmcmctl, as root, and not by a person:
#
#   update.sh               says what will change, asks, and updates
#   update.sh --yes         does not ask
#   update.sh --check       says what will change, and changes nothing
#   update.sh --packages FROM
#                           takes Python's packages from FROM: pypi, an index's
#                           address, or a folder; otherwise from where the last
#                           ones came
#   update.sh --revert      goes back to the version before the last update; run
#                           from the installed copy
#   update.sh --put-back    after an update that was cut off, puts back the version
#                           that was running
#
# LMconman runs until the new version is ready in /opt/lmcm/next. Then it is
# stopped, its database is dumped and changed, when the new version changes it,
# the files are exchanged, and it is started. The version it was updated from
# stays in /opt/lmcm/previous. The configuration is never changed.
#
# When anything fails, the version that was running is put back, with its
# database. After a run that was cut off, by a power cut for one, LMconman does
# not start until --put-back is run. lmcmctl is at the top of /opt/lmcm all along,
# and finds this script in .updating/. What is done is written into
# /opt/lmcm/updates.log.

set -euo pipefail
umask 022
export LC_ALL=C.UTF-8

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=install/service.sh
. "$root/install/service.sh"
speaker=lmcmctl

# While an update is under way, $target/.updating holds: phase, how far it is;
# kind, update or revert; out and in, the entries of the version that leaves and
# of the one that comes; dump, the dump of the database made before it was
# changed; units, the unit files as they were; and install, this script and what
# it sources. $target/.stopped keeps the service from starting.

# note NAME VALUE: writes VALUE as $target/.updating/NAME, which appears whole.
note() {
  printf '%s\n' "$2" > "$target/.updating/$1.part"
  sync -- "$target/.updating/$1.part"
  mv -f -- "$target/.updating/$1.part" "$target/.updating/$1"
  sync -- "$target/.updating"
}

noted() { cat -- "$target/.updating/$1" 2> /dev/null || true; }

# forget: ends the update under way, all at once, and removes what it needed.
forget() {
  rm -rf -- "$target/.updated"
  mv -T -- "$target/.updating" "$target/.updated"
  rm -rf -- "$target/.updated" "$target/.older" "$target/next"
}

# move_all LIST FROM TO: moves every entry named in the file LIST that is in FROM
# and not in TO.
move_all() {
  local entry
  while IFS= read -r entry; do
    if [[ -e $2/$entry && ! -e $3/$entry ]]; then
      mv -T -- "$2/$entry" "$3/$entry"
    fi
  done < "$1"
}

# parts_of FOLDER: prints what is exchanged of the LMconman in FOLDER: all it
# consists of but lmcmctl, with its Python environment.
parts_of() {
  program_of "$1" | grep -vx lmcmctl
  echo .venv
}

# place_tool FOLDER: puts the lmcmctl of FOLDER in the place of the one there, at
# once.
place_tool() {
  cp -p -- "$1/lmcmctl" "$target/.lmcmctl.part"
  mv -f -- "$target/.lmcmctl.part" "$target/lmcmctl"
}

# exchange: moves the version that runs into previous/ and the one in next/ into
# its place. Everything is in the target when the phase is "ready", some of it in
# previous/ when it is "out", and some of the new version still in next/ when it
# is "in".
exchange() {
  if [[ $(noted kind) == update && -e $target/previous ]]; then
    mv -T -- "$target/previous" "$target/.older"
  fi
  install -d -m 755 -o "$own_user" -g "$own_user" -- "$target/previous"
  cp -p -- "$target/lmcmctl" "$target/previous/lmcmctl"
  note phase out
  move_all "$target/.updating/out" "$target" "$target/previous"
  note phase in
  move_all "$target/.updating/in" "$target/next" "$target"
  place_tool "$target/next"
}

# exchange_back: undoes exchange, from wherever it stopped, and can itself be
# stopped and run again.
exchange_back() {
  if [[ $(noted phase) == in ]]; then
    install -d -m 755 -o "$own_user" -g "$own_user" -- "$target/next"
    move_all "$target/.updating/in" "$target" "$target/next"
    note phase out
  fi
  if [[ $(noted phase) == out ]]; then
    move_all "$target/.updating/out" "$target/previous" "$target"
    [[ ! -e $target/previous/lmcmctl ]] || place_tool "$target/previous"
    rm -rf -- "$target/previous"
    note phase ready
  fi
  if [[ $(noted kind) == update ]]; then
    rm -rf -- "$target/next"
    if [[ -e $target/.older ]]; then
      rm -rf -- "$target/previous"
      mv -T -- "$target/.older" "$target/previous"
    fi
  elif [[ -e $target/next ]]; then
    rm -rf -- "$target/previous"
    mv -T -- "$target/next" "$target/previous"
  fi
}

# database FOLDER SCRIPT ARGS...: runs FOLDER/install/SCRIPT as the owner of the
# database's password.
database() {
  local folder=$1 script=$2
  shift 2
  as "$own_user" env LMCONMAN_CONFIG_DIR="$target/config" "$folder/install/$script" "$@"
}

# storage_path: prints the folder of people's files.
storage_path() {
  local storage=
  eval "$(as "$own_user" env LMCONMAN_CONFIG_DIR="$target/config" \
    "$target/.venv/bin/python" -I "$target/lib/lmcm/config.py" storage=storage.root_path)"
  [[ -n $storage ]] || fail "storage.root_path is not set in $target/config/config.yml"
  printf '%s\n' "$storage"
}

# unit_of FOLDER UNIT: prints the unit file UNIT of the LMconman in FOLDER, with
# the folder of people's files the installed one has.
unit_of() {
  local writes
  writes=$(grep '^ReadWritePaths=' "$units/lmcm.service" 2> /dev/null || true)
  sed "s|^ReadWritePaths=.*|${writes:-&}|" "$1/install/systemd/$2"
}

# place_units: puts the unit files of the version that came in the place of the
# ones of the version that left, but not of one changed since.
place_units() {
  local unit
  for unit in lmcm.service lmcm-refresh.service lmcm-refresh.timer; do
    if cmp -s -- "$units/$unit" <(unit_of "$target/previous" "$unit"); then
      unit_of "$target" "$unit" > "$target/.updating/unit"
      install -m 644 -- "$target/.updating/unit" "$units/$unit"
    elif ! cmp -s -- "$target/install/systemd/$unit" "$target/previous/install/systemd/$unit"; then
      printf '%s was changed on this machine, and is left as it is. The new version changes it too; compare it with %s\n' \
        "$units/$unit" "$target/install/systemd/$unit"
    fi
  done
  systemctl daemon-reload
}

stop_service() {
  touch -- "$target/.stopped"
  systemctl stop lmcm-refresh.timer lmcm-refresh.service lmcm.service
}

start_service() {
  rm -f -- "$target/.stopped"
  systemctl reset-failed lmcm.service lmcm-refresh.service 2> /dev/null || true
  systemctl start lmcm.service lmcm-refresh.timer
}

# prepare: makes the new version ready in next/, while the old one runs.
prepare() {
  local said
  rm -rf -- "$target/next"
  install -d -m 755 -- "$target/next"
  begin "Copying LMconman $to into $target/next"
  lay_out "$root" "$target/next"
  begin "Installing its Python packages, each checked against its hash"
  make_environment "$target/next" "$packages"
  begin "Checking that it can use your configuration"
  said=$(as "$run_user" env LMCONMAN_CONFIG_DIR="$target/config" PYTHONPATH="$target/next/lib" \
    "$target/next/.venv/bin/python" -c 'import sys
from lmcm import config
try:
    config.load()
except config.ConfigError as e:
    sys.exit(str(e))' 2>&1) || fail "LMconman $to cannot use it: $said"
}

# change: takes LMconman from one version to the other. PENDING is what the one
# that comes changes in the database, and RESTORE the dump it needs instead.
change() {
  local dumped
  rm -rf -- "$target/.older"
  [[ $kind == update ]] || rm -rf -- "$target/next"
  mkdir -- "$target/.updating" "$target/.updating/units" "$target/.updating/install"
  cp -p -- "$units"/lmcm.service "$units"/lmcm-refresh.service "$units"/lmcm-refresh.timer "$target/.updating/units/"
  cp -p -- "$root/install/update.sh" "$root/install/service.sh" "$target/.updating/install/"
  note kind "$kind"
  note out "$(parts_of "$target")"
  note in "$(parts_of "$coming")"
  note phase ready
  if [[ $kind == revert ]]; then
    mv -T -- "$target/previous" "$target/next"
  fi

  begin "Stopping LMconman"
  stop_service
  if [[ -n $pending || -n $restore ]]; then
    begin "Dumping the database"
    dumped=$(database "$target" dump_database.sh)
    printf '%s\n' "$dumped"
    note dump "${dumped##* to }"
  fi
  if [[ -n $pending ]]; then
    begin "Changing the database"
    database "$target/next" migrate.sh --no-dump
  elif [[ -n $restore ]]; then
    begin "Putting the database back to what it was before the update"
    database "$target" restore_database.sh "$restore" --no-dump --confirm-db "$db_name"
  fi
  begin "Putting LMconman $to in its place"
  exchange
  [[ ! -s $target/.updating/dump ]] || install -m 644 -- "$target/.updating/dump" "$target/previous/.dump"
  place_units
  begin "Starting LMconman $to"
  start_service
  begin "Checking that it works"
  confirm_working "$storage"
}

# put_back: takes an update that failed or was cut off back to the version that
# was running, its files, its unit files and its database.
put_back() {
  local dump unit unlike
  if [[ ! -s $target/.updating/phase ]]; then
    forget
    return
  fi
  stop_service
  exchange_back
  for unit in "$target"/.updating/units/*; do
    install -m 644 -- "$unit" "$units/"
  done
  systemctl daemon-reload
  dump=$(noted dump)
  if [[ -n $dump ]]; then
    unlike=$(database "$target" migrate.sh --newer)
    [[ -n $unlike ]] || unlike=$(database "$target" migrate.sh --pending)
    [[ -z $unlike ]] || database "$target" restore_database.sh "$dump" --no-dump --confirm-db "$(name_of_database)"
  fi
  start_service
  confirm_working "$(storage_path)"
  forget
}

# name_of_database: prints the database's name.
name_of_database() {
  local name=
  eval "$(as "$own_user" env LMCONMAN_CONFIG_DIR="$target/config" \
    "$target/.venv/bin/python" -I "$target/lib/lmcm/config.py" name=db.dbname)"
  printf '%s\n' "$name"
}

# put_back_or_say: runs put_back whole, or says how to go on. The keys and signals
# that would stop it are not heard.
put_back_or_say() {
  local status
  trap '' INT TERM HUP
  set +e
  (set -e; put_back)
  status=$?
  set -e
  trap - INT TERM HUP
  (( status == 0 )) ||
    fail "the version that was running could not be put back, and LMconman is stopped. Put right what the lines above say, and try again with: sudo $target/lmcmctl upgrade"
}

# notes: prints the changelog's summaries of the versions after FROM, up to TO.
notes() {
  local line version='' on=
  while IFS= read -r line; do
    if [[ $line =~ ^##\ \[([^]]+)\] ]]; then
      version=${BASH_REMATCH[1]}
      on=
      if is_later "$version" "$from" && ! is_later "$version" "$to"; then
        on=1
        printf '\nWhat %s brings:\n' "$version"
      fi
    elif [[ $line == "### Commits" || $line == --- ]]; then
      on=
    elif [[ -n $on && -n $line ]]; then
      printf '  %s\n' "$line"
    fi
  done < "$root/CHANGELOG.md"
}

# plan_update: finds what an update to this copy's version is.
plan_update() {
  local -a missing=()
  local file
  coming=$root
  [[ $root != "$target" ]] || fail "this copy is the installed one. To update it: sudo $target/lmcmctl upgrade"
  to=$(version_of "$root")
  if [[ $to == "$from" ]]; then
    printf 'LMconman %s is what is installed, and nothing was changed.\n' "$from"
    exit 0
  fi
  is_later "$to" "$from" ||
    fail "this copy is LMconman $to, and $from is installed, which is later. To go back to the version before the last update: sudo $target/lmcmctl revert"
  mapfile -t missing < <(missing_programs)
  stop_for "${missing[@]}"
  [[ -n $packages ]] || packages=$(cat -- "$target/config/packages" 2> /dev/null || echo pypi)
  [[ -z $(packages_problem "$packages") ]] || fail "$packages cannot give the packages: $(packages_problem "$packages")"
  printf 'LMconman %s will be updated to %s, with its Python packages from %s.\n' "$from" "$to" "$packages"
  notes
  for file in "$root"/db/migrations/*.sql; do
    if [[ -e $file ]] && is_later "$(basename -- "$file" .sql)" "$from"; then
      printf '\nThe database is changed. It is dumped first.\n'
      break
    fi
  done
}

# plan_revert: finds what going back is.
plan_revert() {
  local unknown
  coming=$target/previous
  [[ -s $coming/VERSION ]] || fail "there is no earlier version in $coming to go back to, and nothing was changed"
  [[ $root == "$target" ]] || fail "run it from the installed LMconman: sudo $target/lmcmctl revert"
  to=$(version_of "$coming")
  printf 'LMconman %s will be put back to %s.\n' "$from" "$to"
  unknown=$(database "$coming" migrate.sh --newer)
  if [[ -n $unknown ]]; then
    restore=$(cat -- "$coming/.dump" 2> /dev/null || true)
    [[ -n $restore ]] || fail "the database was changed for a later version ($unknown), and there is no record of the dump made before. Nothing was changed"
    as "$own_user" test -r "$restore" || fail "the dump made before the update, $restore, is not there, and LMconman $to cannot use the database as it is. Nothing was changed"
    printf '\nThe database goes back too, to %s.\nEVERYTHING WRITTEN SINCE THEN IS LOST: chats, accounts and settings. It is dumped first.\n' "$restore"
  fi
}

main() {
  local kind=update mode='' yes='' packages='' coming from to='' pending='' restore='' storage db_name status reply
  while (( $# )); do
    case $1 in
      --check) mode=check ;;
      --yes) yes=1 ;;
      --revert) kind=revert ;;
      --put-back) mode=put-back ;;
      --packages)
        (( $# >= 2 )) || fail "--packages needs pypi, an index's address, or a folder"
        packages=$2
        shift ;;
      -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 0 ;;
      *) fail "unknown option: $1. See lmcmctl help" ;;
    esac
    shift
  done
  (( EUID == 0 )) || fail "run it with sudo: it stops and starts a service"
  [[ ! -e $target/.installing ]] || fail "the installation in $target is not finished. Run install/install.sh again"
  [[ -s $target/config/config.yml ]] || fail "there is no LMconman in $target that install/install.sh installed"
  only_run

  if [[ $mode == put-back ]]; then
    [[ -e $target/.updating ]] || fail "no update was cut off, and nothing was changed"
    echo "The last update was cut off. The version that was running is put back."
    put_back_or_say
    printf 'LMconman %s is back and working. To update it, give the same command as before.\n' "$(version_of "$target")"
    exit 0
  fi
  [[ ! -e $target/.updating ]] ||
    fail "the last update was cut off. Put back the version that was running first: sudo $target/lmcmctl upgrade"

  from=$(version_of "$target")
  "plan_$kind"
  if [[ $mode == check ]]; then
    printf '\nNothing was changed.\n'
    exit 0
  fi
  printf '\nLMconman is stopped for a moment. A reply being written then is kept as far as it got.\n'
  if [[ -z $yes ]]; then
    [[ -t 0 ]] || fail "there is no terminal to ask at; give --yes to go on"
    read -rp "Go on? [y/N] " reply
    [[ $reply == [yY] || $reply == [yY][eE][sS] ]] || fail "nothing was changed"
  fi

  # From here on, everything printed goes into the log too.
  touch -- "$target/updates.log"
  chown "$own_user:$own_user" -- "$target/updates.log"
  chmod 640 -- "$target/updates.log"
  exec > >(trap '' INT TERM HUP PIPE; exec tee -a -- "$target/updates.log" 9>&-) 2>&1
  logger=$!
  trap 'exec >&- 2>&-; wait "$logger"' EXIT
  printf '\n%s  %s -> %s (%s)\n' "$(date '+%Y-%m-%d %H:%M:%S %Z')" "$from" "$to" "$kind"

  storage=$(storage_path)
  db_name=$(name_of_database)
  trap ':' INT TERM HUP
  set +e
  (
    set -e
    if [[ $kind == update ]]; then
      prepare
      coming=$target/next
    fi
    [[ -n $restore ]] || pending=$(database "$coming" migrate.sh --pending)
    change
  )
  status=$?
  set -e
  if (( status != 0 )); then
    if [[ ! -e $target/.updating ]]; then
      [[ $kind == revert ]] || rm -rf -- "$target/next"
      fail "stopped, and nothing was changed. LMconman $from runs as before"
    fi
    printf '\nThis failed. LMconman %s is put back.\n' "$from"
    put_back_or_say
    fail "LMconman could not be taken to $to, for the reason above. LMconman $from is back and working, with everything that was in it"
  fi
  trap '' INT TERM HUP
  [[ $kind == revert ]] || keep_packages "$packages"
  forget
  printf '\nLMconman %s is running. Version %s stays in %s; to go back to it: sudo %s/lmcmctl revert\n' \
    "$to" "$from" "$target/previous" "$target"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  main "$@"
  exit
fi
