# shellcheck shell=bash
# shellcheck disable=SC2034  # what is set here is used by the scripts that source it
# Shared by install/install.sh and install/update.sh, which source it: where
# LMconman is installed, how a copy of it is laid out with its packages, and how
# its service is checked. It needs no configuration and changes nothing itself.

target=/opt/lmcm
units=/etc/systemd/system
run_user=lmcm
own_user=lmcm-update
port=8642
lock=/run/lmcm-install.lock

step=
speaker=$(basename -- "$0")

# fail MESSAGE: prints MESSAGE under the name in speaker and exits.
fail() {
  printf '\n%s: %s\n' "$speaker" "$1" >&2
  exit 1
}

# begin TEXT: names the step that starts here.
begin() {
  step=$1
  printf '%s...\n' "$step"
}

# as USER COMMAND...: runs COMMAND as USER, with a clean environment, from /.
as() {
  local user=$1
  shift
  (cd / && env -i PATH="$PATH" LC_ALL="$LC_ALL" HOME=/nonexistent runuser -u "$user" -- "$@")
}

# only_run: stops when another run of the installer or the updater is going.
only_run() {
  command -v flock > /dev/null || return 0
  exec 9> "$lock"
  flock -n 9 || fail "another run of the installer or the updater is still going"
}

# program_of FOLDER: prints what a version of LMconman consists of, the entries
# at the top of its FOLDER, from FOLDER/install/program.txt.
program_of() {
  local entry
  while IFS= read -r entry || [[ -n $entry ]]; do
    [[ $entry =~ ^[A-Za-z0-9._-]+$ && ! $entry =~ ^\.\.?$ ]] || fail "$1/install/program.txt names '$entry', which is not a file's name"
    printf '%s\n' "$entry"
  done < "$1/install/program.txt"
}

# version_of FOLDER: prints the version of the LMconman in FOLDER.
version_of() {
  local version
  version=$(cat -- "$1/VERSION") || fail "$1 has no VERSION"
  [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?$ ]] || fail "$1/VERSION is not a version"
  printf '%s\n' "$version"
}

# is_later A B: whether the version A comes after B.
is_later() {
  [[ $1 != "$2" && $(printf '%s\n' "${1/-/\~}" "${2/-/\~}" | sort -V | tail -1) == "${1/-/\~}" ]]
}

# missing_programs: prints a line for each program LMconman needs and this
# machine lacks.
missing_programs() {
  local command version
  [[ -d /run/systemd/system ]] || echo "systemd, running this machine"
  for command in runuser useradd flock tar; do
    command -v "$command" > /dev/null || echo "the command $command"
  done
  command -v gpgv > /dev/null || echo "gpgv, which checks a release's signature (on Debian, gpgv)"
  if ! command -v python3 > /dev/null; then
    echo "Python 3.11 or newer, with its venv module (on Debian, python3 and python3-venv)"
  elif ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    echo "Python 3.11 or newer; this machine has $(python3 -I -c 'import platform; print(platform.python_version())')"
  elif ! python3 -I -c 'import ensurepip, venv' 2> /dev/null; then
    echo "Python's venv module (on Debian, python3-venv)"
  fi
  for command in psql pg_dump pg_restore; do
    version=$( (LC_ALL=C "$command" --version 2> /dev/null || true) | grep -oE '[0-9]+' | head -1 || true)
    [[ ${version:-0} -ge 16 ]] ||
      echo "$command of PostgreSQL 16 or newer${version:+; this machine has $version} (on Debian, postgresql)"
  done
}

# stop_for MISSING...: stops with a list of what LMconman needs, when there is any.
stop_for() {
  (( $# > 0 )) || return 0
  printf '\nLMconman needs what this machine does not have:\n' >&2
  printf '  - %s\n' "$@" >&2
  fail "nothing was changed"
}

# lay_out FROM TO: puts the LMconman in FROM into the folder TO, in the place of
# any there, with lmcm-update as its owner.
lay_out() {
  local entry list
  local -a entries
  list=$(program_of "$1")
  mapfile -t entries <<< "$list"
  for entry in "${entries[@]}"; do
    [[ -e $1/$entry ]] || fail "$1 is not a whole copy of LMconman: $entry is missing"
  done
  for entry in "${entries[@]}"; do
    rm -rf -- "${2:?}/$entry"
  done
  tar -C "$1" --exclude=__pycache__ -cf - -- "${entries[@]}" | tar -C "$2" --no-same-owner --no-same-permissions -xf -
  chmod -R u=rwX,go=rX -- "${entries[@]/#/$2/}"
  chown "$own_user:$own_user" -- "$2"
  chown -R "$own_user:$own_user" -- "${entries[@]/#/$2/}"
}

# make_environment FOLDER PACKAGES: makes FOLDER/.venv, with the packages of the
# LMconman in FOLDER, each checked against its hash. PACKAGES is pypi, an index's
# address, or a folder.
make_environment() {
  local -a index=(--index-url https://pypi.org/simple)
  case $2 in
    pypi) ;;
    /*) index=(--no-index --find-links "$2") ;;
    *) index=(--index-url "$2") ;;
  esac
  as "$own_user" python3 -m venv "$1/.venv"
  as "$own_user" "$1/.venv/bin/python" -m pip --isolated --disable-pip-version-check --quiet install \
    --no-cache-dir --only-binary=:all: --require-hashes "${index[@]}" -r "$1/install/requirements-hashes.txt"
  as "$own_user" "$1/.venv/bin/python" -m compileall -q -s "$1" -p "$target" "$1/lib"
}

# packages_problem PACKAGES: prints what is wrong with it as a source of
# packages, or nothing.
packages_problem() {
  [[ $1 == pypi || $1 =~ ^https?://[^[:space:]]+$ || ( $1 == /* && -d $1 ) ]] ||
    echo "it has to be pypi, an http:// or https:// address, or a folder that is there"
}

# keep_packages PACKAGES: writes down where the packages come from, for the next
# update.
keep_packages() {
  (umask 077 && printf '%s\n' "$1" > "$target/config/packages")
  chown "$own_user:$own_user" -- "$target/config/packages"
}

# answers_at PATH: whether LMconman answers PATH with status 200.
answers_at() {
  python3 -I -c "import urllib.request as u
u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:$port$1', timeout=5)" 2> /dev/null
}

# confirm_working STORAGE: waits until LMconman answers, and stops when it does
# not, or when a part of it does not work. STORAGE is the folder of people's files.
confirm_working() {
  local tries=0 trouble=
  until answers_at /api/health; do
    tries=$((tries + 1))
    if (( tries >= 30 )) || [[ $(systemctl show -P SubState lmcm.service) =~ ^(auto-restart|failed)$ ]]; then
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
  as "$run_user" test -w "$1" || trouble="it may not write to $1"
  [[ -z $trouble ]] || fail "LMconman answers, but $trouble"
}
