"""Writes config.yml and .env from their templates and the installer's answers,
for install/install.sh, which runs it as root with LMconman's own Python:

    .venv/bin/python -I install/configure.py FOLDER OWNER GROUP

FOLDER gets both files: config.yml, which OWNER may write and GROUP may read, and
.env, which OWNER alone may read. The answers are read from the environment,
under install.config's names with INSTALL_ before them, and the two folders inside
DATA_PATH as INSTALL_STORAGE_PATH and INSTALL_BACKUP_PATH. It reads both files back
as LMconman does, and ends with an error when a value is not the one given. No
value is printed.
"""

import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def reader():
    """lib/lmcm/config.py, loaded by its path."""
    spec = importlib.util.spec_from_file_location("config", ROOT / "lib" / "lmcm" / "config.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["config"] = module
    spec.loader.exec_module(module)
    return module


def settings(answer: dict[str, str]) -> dict[str, object]:
    """The settings of config.yml the answers give, by section.key."""
    given = {
        "server.public_url": answer["PUBLIC_URL"],
        "db.host": answer["DB_HOST"],
        "db.port": int(answer["DB_PORT"]),
        "db.dbname": answer["DB_NAME"],
        "db.user": answer["DB_USER"],
        "db.password": answer["DB_PASSWORD"],
        "db.backup_path": answer["BACKUP_PATH"],
        "storage.root_path": answer["STORAGE_PATH"],
        "auth.state_secret": answer["STATE_SECRET"],
        "auth.cookie_secure": answer["PUBLIC_URL"].startswith("https://"),
        "connections.encryption_key": answer["CONNECTION_KEY"],
    }
    if answer["NEXTCLOUD_LOGIN"] == "yes":
        given |= {
            "auth.nextcloud_login": True,
            "nextcloud.instance_address": answer["NEXTCLOUD_URL"],
            "nextcloud.client_id": answer["NEXTCLOUD_CLIENT_ID"],
            "nextcloud.client_secret": answer["NEXTCLOUD_CLIENT_SECRET"],
        }
    return given


def filled(template: str, given: dict[str, object]) -> str:
    """TEMPLATE, a config.yml, with each setting of GIVEN in place of the one
    there, commented out or not; its comments stay."""
    left, section, lines = dict(given), "", []
    for line in template.splitlines():
        if heading := re.match(r"([a-z_]+):", line):
            section = heading[1]
        setting = re.match(r"  (?:# )?([a-z_]+):", line)
        if setting and (name := f"{section}.{setting[1]}") in left:
            line = f"  {setting[1]}: {json.dumps(left.pop(name), ensure_ascii=False)}"
        lines.append(line)
    if left:
        sys.exit(f"configure.py: config.yml.template has no {', '.join(left)}")
    return "\n".join(lines) + "\n"


def write(path: Path, text: str, owner: str, group: str, mode: int) -> None:
    """TEXT as the file PATH, which appears whole, with its owner and MODE."""
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    shutil.chown(part, owner, group)
    part.chmod(mode)
    part.replace(path)


def main(folder: Path, owner: str, group: str) -> None:
    answer = {name.removeprefix("INSTALL_"): value for name, value in os.environ.items() if name.startswith("INSTALL_")}
    config = reader()
    given = settings(answer)
    database_owner = {"user": answer["DB_ADMINUSER"], "password": answer["DB_ADMINPW"]}

    env = (ROOT / ".env.template").read_text()
    for key, name in config.OWNER.items():
        env, found = re.subn(rf"(?m)^{name}=.*$", lambda _: f'{name}="{database_owner[key]}"', env)
        if found != 1:
            sys.exit(f"configure.py: .env.template has no {name}")
    write(folder / "config.yml", filled((ROOT / "config.yml.template").read_text(), given), owner, group, 0o640)
    write(folder / ".env", env, owner, owner, 0o600)

    try:
        config.load(folder)
        raw = config.load_raw(folder)
    except config.ConfigError as e:
        sys.exit(f"configure.py: {e}")
    wrong = [name for name, value in given.items() if config.setting(raw, name) != value]
    if wrong or raw["owner"] != database_owner:
        sys.exit(f"configure.py: not read back as given: {', '.join(wrong) or 'the owner'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
