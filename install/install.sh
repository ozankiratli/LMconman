#!/usr/bin/env bash
# Installs LMconman on this machine, as a service that starts with it, from the
# copy of LMconman this script is in.
#
#   sudo install/install.sh            asks its questions, then installs
#   sudo install/install.sh --yes      does not ask whether to go on
#   sudo install/install.sh --check    says what is missing and what it would do,
#                                      and changes nothing
#
# The answers can be written beforehand into install.config, in that copy, from
# install.config.template; it then asks only for what is empty there. Whatever is
# typed or made is written there too, and the file is removed once LMconman is
# confirmed working.
#
# LMconman goes into /opt/lmcm. The system user lmcm-update owns it, and the
# system user lmcm runs it. A run that stopped leaves /opt/lmcm/.installing, and
# the next one goes on from there. An installation that is complete is left as it
# is: this is not how LMconman is updated.

set -euo pipefail
umask 022
export LC_ALL=C.UTF-8

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
answers=$root/install.config
target=/opt/lmcm
marker=$target/.installing
units=/etc/systemd/system
run_user=lmcm
own_user=lmcm-update
port=8642
# What goes into the target, from the top of the copy.
program=(lib db install docs config.yml.template .env.template LICENSE README.md SOURCES.md)

# The answers' names, in the order they are asked for.
names=(PUBLIC_URL DB_HOST DB_PORT DB_NAME DB_ADMINUSER DB_ADMINPW DB_USER DB_PASSWORD
  STATE_SECRET CONNECTION_KEY STORAGE_PATH BACKUP_PATH PACKAGES
  NEXTCLOUD_URL NEXTCLOUD_CLIENT_ID NEXTCLOUD_CLIENT_SECRET)
declare -A answer=()
declare -A default=(
  [DB_HOST]=127.0.0.1 [DB_PORT]=5432 [DB_NAME]=lmcm_db [DB_ADMINUSER]=lmcm_db_admin [DB_USER]=lmcm_db_app
  [DB_ADMINPW]=generate [DB_PASSWORD]=generate [STATE_SECRET]=generate [CONNECTION_KEY]=generate
  [STORAGE_PATH]=/var/lib/lmconman/storage [BACKUP_PATH]=/var/backups/lmcm [PACKAGES]=pypi [NEXTCLOUD_URL]=none)
declare -A question=(
  [PUBLIC_URL]="The address people will type, such as https://lmconman.example.lan"
  [DB_HOST]="The database's machine"
  [DB_PORT]="Its port"
  [DB_NAME]="The database's name"
  [DB_ADMINUSER]="The role that owns the database"
  [DB_ADMINPW]="Its password"
  [DB_USER]="The role LMconman runs with"
  [DB_PASSWORD]="Its password"
  [STATE_SECRET]="The secret that signs sign-in cookies"
  [CONNECTION_KEY]="The secret that encrypts your model servers' keys"
  [STORAGE_PATH]="The folder for people's files"
  [BACKUP_PATH]="The folder for the database's dumps"
  [PACKAGES]="Python's packages: pypi, an index's address, or a folder"
  [NEXTCLOUD_URL]="Your Nextcloud's address, to sign in with it, or none"
  [NEXTCLOUD_CLIENT_ID]="The client id Nextcloud gave"
  [NEXTCLOUD_CLIENT_SECRET]="The client secret Nextcloud gave")

step=
fail() {
  printf '\ninstall.sh: %s\n' "$1" >&2
  exit 1
}

# begin TEXT: names the step that starts here.
begin() {
  step=$1
  printf '%s...\n' "$step"
}

on_exit() {
  local status=$?
  (( status == 0 )) || [[ -z $step ]] ||
    printf 'install.sh: stopped while: %s\nWhat was done so far stays. Once this is put right, run the same command again.\n' "$step" >&2
}
trap on_exit EXIT

# as USER COMMAND...: runs COMMAND as USER, with a clean environment, from /.
as() {
  local user=$1
  shift
  (cd / && env -i PATH="$PATH" LC_ALL="$LC_ALL" HOME=/nonexistent runuser -u "$user" -- "$@")
}

is_secret() { [[ $1 =~ ^(DB_ADMINPW|DB_PASSWORD|STATE_SECRET|CONNECTION_KEY|NEXTCLOUD_CLIENT_SECRET)$ ]]; }

is_local() { [[ ${answer[DB_HOST]} =~ ^(127\.0\.0\.1|localhost|::1)$ ]]; }

# read_answers: fills answer from install.config, when there is one. Its lines are
# read as text and never run.
read_answers() {
  [[ -e $answers || -L $answers ]] || return 0
  [[ -f $answers && ! -L $answers ]] || fail "$answers is not a plain file"
  local mode line key value number=0
  mode=$(stat -c %a -- "$answers")
  (( (8#$mode & 8#077) == 0 )) ||
    fail "others on this machine can open $answers, which holds passwords. Close it first: chmod 600 $answers"
  while IFS= read -r line || [[ -n $line ]]; do
    number=$((number + 1))
    line=${line%$'\r'}
    [[ $line =~ ^[[:space:]]*(#.*)?$ ]] && continue
    [[ $line == *=* ]] || fail "$answers, line $number: not KEY=value"
    key=${line%%=*}
    value=${line#*=}
    [[ -n ${question[$key]+known} ]] || fail "$answers, line $number: $key is not one of the installer's settings"
    if [[ $value =~ ^\"(.*)\"$ || $value =~ ^\'(.*)\'$ ]]; then
      value=${BASH_REMATCH[1]}
    fi
    answer[$key]=$value
  done < "$answers"
}

# save_answers: writes every answer into install.config, in the place of the line
# there or after the last, readable by the person who ran sudo alone.
save_answers() {
  local source=$answers part line key
  local -A written=()
  [[ -e $source ]] || source=$root/install.config.template
  part=$(mktemp "$answers.XXXXXX")
  while IFS= read -r line || [[ -n $line ]]; do
    key=${line%%=*}
    if [[ $line == *=* && -n ${answer[$key]+known} ]]; then
      line="$key=\"${answer[$key]}\""
      written[$key]=1
    fi
    printf '%s\n' "$line"
  done < "$source" > "$part"
  for key in "${names[@]}"; do
    [[ -z ${answer[$key]:-} || -n ${written[$key]:-} ]] || printf '%s="%s"\n' "$key" "${answer[$key]}" >> "$part"
  done
  chown -- "${SUDO_UID:-0}:${SUDO_GID:-0}" "$part"
  mv -f -- "$part" "$answers"
}

# problem_with NAME: prints what is wrong with the answer to NAME, or nothing.
problem_with() {
  local value=${answer[$1]}
  if [[ $value =~ [[:cntrl:]] ]]; then
    echo "it has a character that cannot be typed"
    return
  fi
  case $1 in
    PUBLIC_URL)
      [[ $value =~ ^https?://([A-Za-z0-9.-]+|\[[0-9a-fA-F:]+\])(:[0-9]+)?$ ]] ||
        echo "it has to be http:// or https:// and a name, with nothing after it" ;;
    NEXTCLOUD_URL)
      [[ $value == none || $value =~ ^https?://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._/-]*)?$ ]] ||
        echo "it has to be an http:// or https:// address, or none" ;;
    DB_HOST)
      [[ $value =~ ^[A-Za-z0-9.:-]+$ ]] || echo "it has to be a name or an address" ;;
    DB_PORT)
      [[ $value =~ ^[1-9][0-9]{0,4}$ ]] && (( value <= 65535 )) || echo "it has to be a port's number" ;;
    DB_NAME|DB_ADMINUSER|DB_USER)
      [[ $value =~ ^[a-z_][a-z0-9_]{0,62}$ && ! $value =~ ^(postgres$|template|pg_) ]] ||
        echo "it has to be lowercase letters, digits and _, and not one of PostgreSQL's own names" ;;
    STORAGE_PATH|BACKUP_PATH)
      if [[ ! $value =~ ^(/[A-Za-z0-9._-]+){2,}$ || $value =~ /\.\.?(/|$) ]]; then
        echo "it has to be a full path of at least two folders, of letters, digits, dots, - and _"
      elif [[ $value =~ ^/(home|root|run|tmp|var/tmp|var/run|dev|proc|sys)(/|$) ]]; then
        echo "LMconman's service cannot use a folder there"
      fi ;;
    PACKAGES)
      [[ $value == pypi || $value =~ ^https?://[^[:space:]]+$ || ( $value == /* && -d $value ) ]] ||
        echo "it has to be pypi, an http:// or https:// address, or a folder that is there" ;;
  esac
}

# check_answers: stops at the first answer given that cannot be used.
check_answers() {
  local name problem
  for name in "${names[@]}"; do
    [[ -n ${answer[$name]:-} ]] || continue
    problem=$(problem_with "$name")
    [[ -z $problem ]] || fail "$name cannot be used: $problem"
  done
  [[ -z ${answer[DB_USER]:-} || ${answer[DB_USER]} != "${answer[DB_ADMINUSER]:-}" ]] ||
    fail "DB_USER and DB_ADMINUSER have to be two roles"
  [[ -z ${answer[STORAGE_PATH]:-} || -z ${answer[BACKUP_PATH]:-} ||
    ( ${answer[STORAGE_PATH]}/ != "${answer[BACKUP_PATH]}"/* && ${answer[BACKUP_PATH]}/ != "${answer[STORAGE_PATH]}"/* ) ]] ||
    fail "STORAGE_PATH and BACKUP_PATH have to be apart, neither inside the other"
}

# needed NAME: whether NAME has to be answered, given the answers before it.
needed() {
  [[ $1 != NEXTCLOUD_CLIENT_* || ${answer[NEXTCLOUD_URL]} != none ]]
}

# ask NAME: asks for NAME until the answer can be used.
ask() {
  local name=$1 prompt=${question[$1]} value problem
  if [[ ${default[$name]:-} == generate ]]; then
    prompt+=" (not shown; Enter has one made)"
  elif is_secret "$name"; then
    prompt+=" (not shown)"
  elif [[ -n ${default[$name]:-} ]]; then
    prompt+=" [${default[$name]}]"
  fi
  while true; do
    if is_secret "$name"; then
      IFS= read -rsp "$prompt: " value || fail "no answer"
      echo
    else
      read -rp "$prompt: " value || fail "no answer"
    fi
    answer[$name]=${value:-${default[$name]:-}}
    if [[ -z ${answer[$name]} ]]; then
      echo "  This one is needed."
      continue
    fi
    problem=$(problem_with "$name")
    [[ -n $problem ]] || return 0
    echo "  Not usable: $problem."
  done
}

# fill_answers: gives every answer still empty the one typed, or, with no
# terminal, its default.
fill_answers() {
  local name
  local -a missing=()
  for name in "${names[@]}"; do
    [[ -z ${answer[$name]:-} ]] || continue
    needed "$name" || continue
    if [[ -t 0 && $mode != check ]]; then
      ask "$name"
    elif [[ -n ${default[$name]:-} ]]; then
      answer[$name]=${default[$name]}
    else
      missing+=("$name")
    fi
  done
  (( ${#missing[@]} == 0 )) || [[ $mode == check ]] ||
    fail "there is no terminal to ask at, and $answers does not give: ${missing[*]}"
}

# make_secrets: puts a new random secret in the place of every "generate".
make_secrets() {
  local name
  for name in DB_ADMINPW DB_PASSWORD STATE_SECRET CONNECTION_KEY; do
    [[ ${answer[$name]} != generate ]] ||
      answer[$name]=$(python3 -I -c 'import secrets; print(secrets.token_urlsafe(32))')
  done
}

# superuser ARGS...: runs psql as PostgreSQL's superuser on this machine.
superuser() {
  as postgres psql -X -w -At -p "${answer[DB_PORT]}" "$@"
}

# stop_for MISSING...: stops with a list of what LMconman needs, when there is any.
stop_for() {
  (( $# > 0 )) || return 0
  printf '\nLMconman needs what this machine does not have:\n' >&2
  printf '  - %s\n' "$@" >&2
  fail "nothing was installed"
}

# check_machine: stops with a list of everything LMconman needs and this machine
# lacks, but for the database's server.
check_machine() {
  local -a missing=()
  local command version
  [[ -d /run/systemd/system ]] || missing+=("systemd, running this machine")
  for command in runuser useradd flock tar; do
    command -v "$command" > /dev/null || missing+=("the command $command")
  done
  if ! command -v python3 > /dev/null; then
    missing+=("Python 3.11 or newer, with its venv module (on Debian, python3 and python3-venv)")
  elif ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    missing+=("Python 3.11 or newer; this machine has $(python3 -I -c 'import platform; print(platform.python_version())')")
  elif ! python3 -I -c 'import ensurepip, venv' 2> /dev/null; then
    missing+=("Python's venv module (on Debian, python3-venv)")
  fi
  for command in psql pg_dump; do
    version=$( (LC_ALL=C "$command" --version 2> /dev/null || true) | grep -oE '[0-9]+' | head -1 || true)
    [[ ${version:-0} -ge 16 ]] ||
      missing+=("$command of PostgreSQL 16 or newer${version:+; this machine has $version} (on Debian, postgresql)")
  done
  if command -v python3 > /dev/null && ! systemctl is-active --quiet lmcm.service 2> /dev/null &&
    ! python3 -I -c "import socket; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', $port))" 2> /dev/null; then
    missing+=("port $port on 127.0.0.1, which another program is using")
  fi
  stop_for "${missing[@]}"
}

# check_server: stops when the database is to be on this machine and its
# PostgreSQL server cannot be used.
check_server() {
  local version encoding
  is_local || return 0
  if ! id postgres > /dev/null 2>&1 || ! version=$(superuser -d postgres -c 'SHOW server_version_num' 2> /dev/null); then
    stop_for "a PostgreSQL server running here on port ${answer[DB_PORT]}, which the system user postgres can use"
  elif (( version < 160000 )); then
    stop_for "a PostgreSQL server of version 16 or newer on port ${answer[DB_PORT]}; this one is $((version / 10000))"
  fi
  encoding=$(superuser -d template1 -c 'SHOW server_encoding')
  [[ $encoding == UTF8 ]] || stop_for "a PostgreSQL server whose databases are UTF8; this one's are $encoding"
}

# check_target: stops when /opt/lmcm, or a part of LMconman elsewhere, is there
# and not from a run of this script that stopped.
check_target() {
  local path user shell
  [[ $root != "$target" && $root != "$target"/* ]] ||
    fail "this copy is the installed one. Run the installer from another copy of LMconman"
  [[ ! -e $marker ]] || return 0
  if [[ -e $target/lib/lmcm && -e $target/config/config.yml ]]; then
    printf 'LMconman is already installed in %s, and nothing was changed.\n' "$target"
    exit 0
  fi
  [[ ! -e $target ]] || [[ -d $target && -z $(ls -A -- "$target") ]] ||
    fail "$target is there and is not an installation of LMconman, so nothing was changed"
  for path in "$units"/lmcm.service "$units"/lmcm-refresh.service "$units"/lmcm-refresh.timer; do
    [[ ! -e $path ]] || fail "$path is there already, so nothing was changed"
  done
  for user in "$run_user" "$own_user"; do
    shell=$(getent passwd "$user" | cut -d: -f7) || continue
    [[ $shell == */nologin || $shell == */false ]] ||
      fail "there is a user $user on this machine who can sign in, so nothing was changed"
  done
}

# check_folders: stops when a folder LMconman is to have holds something already,
# unless a run that stopped may have made it.
check_folders() {
  local path
  [[ ! -e $marker ]] || return 0
  for path in "${answer[STORAGE_PATH]}" "${answer[BACKUP_PATH]}"; do
    [[ ! -e $path ]] || [[ -d $path && -z $(ls -A -- "$path") ]] ||
      fail "$path is there already and is not an empty folder, so nothing was installed"
  done
}

describe() {
  local packages=${answer[PACKAGES]}
  [[ $packages != pypi ]] || packages="PyPI, pypi.org"
  cat <<EOF

LMconman will be installed like this:
  address          ${answer[PUBLIC_URL]:-(not given yet)}
  program          $target, as a service on 127.0.0.1:$port
  system users     $run_user, which runs it, and $own_user, which owns its files
  database         ${answer[DB_NAME]} on ${answer[DB_HOST]}:${answer[DB_PORT]}$(is_local && echo ", created if it is not there")
  database roles   ${answer[DB_ADMINUSER]}, its owner, and ${answer[DB_USER]}, which LMconman uses
  people's files   ${answer[STORAGE_PATH]}
  database dumps   ${answer[BACKUP_PATH]}
  Python packages  from $packages
  Nextcloud        ${answer[NEXTCLOUD_URL]}

EOF
  [[ ${answer[PUBLIC_URL]:-} != http://* ]] ||
    printf 'The address is not https://, so browsers will not allow the microphone, and what people\nwrite crosses the network unencrypted.\n\n'
}

make_users() {
  local user shell
  shell=$(command -v nologin || command -v false)
  for user in "$run_user" "$own_user"; do
    id "$user" > /dev/null 2>&1 ||
      useradd --system --user-group --no-create-home --home-dir /nonexistent --shell "$shell" "$user"
  done
}

copy_program() {
  local entry
  for entry in "${program[@]}"; do
    [[ -e $root/$entry ]] || fail "$root is not a whole copy of LMconman: $entry is missing"
  done
  install -d -m 755 -- "$target"
  touch -- "$marker"
  for entry in "${program[@]}"; do
    rm -rf -- "${target:?}/$entry"
  done
  tar -C "$root" --exclude=__pycache__ -cf - -- "${program[@]}" | tar -C "$target" --no-same-owner --no-same-permissions -xf -
  chmod -R u=rwX,go=rX -- "${program[@]/#/$target/}"
  chown "$own_user:$own_user" -- "$target"
  chown -R "$own_user:$own_user" -- "${program[@]/#/$target/}"
}

make_environment() {
  local -a from=(--index-url https://pypi.org/simple)
  case ${answer[PACKAGES]} in
    pypi) ;;
    /*) from=(--no-index --find-links "${answer[PACKAGES]}") ;;
    *) from=(--index-url "${answer[PACKAGES]}") ;;
  esac
  as "$own_user" python3 -m venv "$target/.venv"
  as "$own_user" "$target/.venv/bin/python" -m pip --isolated --disable-pip-version-check --quiet install \
    --no-cache-dir --only-binary=:all: --require-hashes "${from[@]}" -r "$target/install/requirements-hashes.txt"
  as "$own_user" "$target/.venv/bin/python" -m compileall -q "$target/lib"
}

write_configuration() {
  local name
  local -a given=()
  install -d -m 750 -o "$own_user" -g "$run_user" -- "$target/config"
  for name in "${names[@]}"; do
    given+=("INSTALL_$name=${answer[$name]:-}")
  done
  (export "${given[@]}"; "$target/.venv/bin/python" -I "$target/install/configure.py" "$target/config" "$own_user" "$run_user")
}

# sign_in ROLE PASSWORD QUERY: QUERY's answer, asked as ROLE the way LMconman
# connects.
sign_in() {
  (export PGPASSWORD=$2 PGCONNECT_TIMEOUT=10
    cd / && psql -X -w -At -h "${answer[DB_HOST]}" -p "${answer[DB_PORT]}" -U "$1" -d "${answer[DB_NAME]}" -c "$3")
}

create_database() {
  local found
  if is_local; then
    found=$(superuser -d postgres -c "SELECT 'the role ' || rolname FROM pg_roles
      WHERE rolname IN ('${answer[DB_ADMINUSER]}', '${answer[DB_USER]}')
      UNION ALL SELECT 'the database ' || datname FROM pg_database WHERE datname = '${answer[DB_NAME]}'")
    if [[ -z $found ]]; then
      (cd / && "$target/install/create_database.sh" --system-user postgres -X -q -p "${answer[DB_PORT]}" -d postgres)
    elif (( $(wc -l <<< "$found") < 3 )); then
      fail "PostgreSQL has only part of what LMconman needs: $(paste -sd, <<< "$found"). Remove it, or choose other names in $answers"
    fi
  fi
  if ! sign_in "${answer[DB_ADMINUSER]}" "${answer[DB_ADMINPW]}" 'SELECT 1' > /dev/null; then
    is_local && fail "PostgreSQL does not let ${answer[DB_ADMINUSER]} in with the password in $answers"
    fail "cannot connect to ${answer[DB_NAME]} on ${answer[DB_HOST]} as ${answer[DB_ADMINUSER]}. If the database is not there yet, create it, as a superuser of that PostgreSQL:
  sudo $target/install/create_database.sh -h ${answer[DB_HOST]} -p ${answer[DB_PORT]} -U postgres -d postgres"
  fi
  sign_in "${answer[DB_USER]}" "${answer[DB_PASSWORD]}" 'SELECT 1' > /dev/null ||
    fail "PostgreSQL does not let ${answer[DB_USER]} in with the password in $answers"
}

build_schema() {
  local tables accounts=
  tables=$(sign_in "${answer[DB_ADMINUSER]}" "${answer[DB_ADMINPW]}" "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
  if (( tables > 0 )); then
    ! grep -qx schema "$marker" || return 0
    accounts=$(sign_in "${answer[DB_ADMINUSER]}" "${answer[DB_ADMINPW]}" \
      "SELECT count(*) FROM accounts WHERE to_regclass('public.connections') IS NOT NULL" 2> /dev/null) || true
    [[ $accounts == 0 ]] || fail "the database ${answer[DB_NAME]} already has $tables tables, which the installer leaves as they are"
  else
    as "$own_user" "$target/install/build_schema.sh" --new
  fi
  echo schema >> "$marker"
}

make_folders() {
  local path
  for path in "${answer[STORAGE_PATH]}" "${answer[BACKUP_PATH]}"; do
    mkdir -p -- "$(dirname -- "$path")"
  done
  install -d -m 700 -o "$run_user" -g "$run_user" -- "${answer[STORAGE_PATH]}"
  install -d -m 700 -o "$own_user" -g "$own_user" -- "${answer[BACKUP_PATH]}"
}

start_service() {
  local unit
  for unit in lmcm.service lmcm-refresh.service lmcm-refresh.timer; do
    sed "s|^ReadWritePaths=.*|ReadWritePaths=${answer[STORAGE_PATH]}|" "$target/install/systemd/$unit" > "$units/$unit"
    chmod 644 -- "$units/$unit"
  done
  systemctl daemon-reload
  systemctl --quiet enable lmcm.service lmcm-refresh.timer
  systemctl restart lmcm.service lmcm-refresh.timer
}

# answers_at PATH: whether LMconman answers PATH with status 200.
answers_at() {
  python3 -I -c "import urllib.request as u
u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:$port$1', timeout=5)" 2> /dev/null
}

confirm_working() {
  local tries=0 trouble=
  until answers_at /api/health; do
    tries=$((tries + 1))
    if (( tries >= 30 )); then
      journalctl -u lmcm.service -n 15 -o cat --no-pager >&2 || true
      fail "LMconman does not answer on 127.0.0.1:$port. The lines above are the last it wrote"
    fi
    sleep 1
  done
  answers_at / || trouble="its page does not load"
  systemctl is-active --quiet lmcm.service || trouble="its service is not running"
  systemctl start lmcm-refresh.service || trouble="its refresh fails; see journalctl -u lmcm-refresh.service"
  systemctl is-active --quiet lmcm-refresh.timer || trouble="its refresh's timer is not running"
  as "$run_user" test -r "$target/config/config.yml" || trouble="it may not read its configuration"
  ! as "$run_user" test -r "$target/config/.env" || trouble="it can read the database owner's password"
  as "$run_user" test -w "${answer[STORAGE_PATH]}" || trouble="it may not write to ${answer[STORAGE_PATH]}"
  [[ -z $trouble ]] || fail "LMconman answers, but $trouble"
}

mode=
yes=
while (( $# )); do
  case $1 in
    --check) mode=check ;;
    --yes) yes=1 ;;
    -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) fail "unknown option: $1. See install.sh --help" ;;
  esac
  shift
done

(( EUID == 0 )) || fail "run it with sudo: it makes system users and a service"
if command -v flock > /dev/null; then
  exec 9> /run/lmcm-install.lock
  flock -n 9 || fail "another run of the installer is still going"
fi

check_target
check_machine
read_answers
check_answers
fill_answers
check_answers
[[ $mode == check ]] || save_answers
check_folders
check_server
describe
if [[ $mode == check ]]; then
  echo "This machine has what LMconman needs. Nothing was changed."
  exit 0
fi
if [[ -z $yes ]]; then
  [[ -t 0 ]] || fail "there is no terminal to ask at; give --yes to go on"
  read -rp "Install LMconman? [y/N] " reply
  [[ $reply == [yY] || $reply == [yY][eE][sS] ]] || fail "nothing was installed, and your answers are in $answers"
fi
make_secrets
save_answers

begin "Making the system users"
make_users
begin "Copying LMconman into $target"
copy_program
begin "Installing its Python packages, each checked against its hash"
make_environment
begin "Writing its configuration"
write_configuration
begin "Creating the database"
create_database
begin "Making its folders"
make_folders
begin "Building the database's schema"
build_schema
begin "Starting LMconman"
start_service
begin "Checking that it works"
confirm_working
step=
rm -f -- "$marker" "$answers"

cat <<EOF

LMconman is installed and working, and starts with this machine.

Its configuration, the passwords and secrets included, is in $target/config/, and
install.config has been removed. Keep a copy of that folder somewhere safe: without
connections.encryption_key, the keys of your model servers have to be entered again.

What is left for you:
  1. Have your reverse proxy serve ${answer[PUBLIC_URL]} from http://127.0.0.1:$port.
  2. Open ${answer[PUBLIC_URL]} and make the first account at once: it is the
     administrator's, whoever makes it.

To see how it is doing:  systemctl status lmcm      journalctl -u lmcm
EOF
