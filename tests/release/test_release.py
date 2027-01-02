"""Tests a release from its version to an installation: the scripts in dev/scripts/,
the tools in dev/tools/ and the Makefile, run as the developer and the workflows run
them, in a repository made up for each test with a key of its own, and then
lib/lmcm/releases.py, which finds and opens what they made. Nothing is asked of the
network: what it would answer is read from repo/. That part is tested in
tests/install/test_install.sh. Needs git, make, gpg, gpgv
and node.

    python3 -m unittest discover -s tests/release
"""

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from html import unescape
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from lmcm import releases  # noqa: E402

# What has gpg take the time to be a day in 2020, for a key that has expired since.
THEN = ("--faked-system-time", "20200101T000000")
PLACEHOLDER = "_Summary goes here. It becomes the body of the GitHub release._"


def quietly(*command: str) -> bytes:
    return subprocess.run(command, check=True, capture_output=True).stdout


class ReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        home = Path(folder.name) / "gnupg"
        home.mkdir(mode=0o700)
        change = mock.patch.dict(os.environ, {
            "GNUPGHOME": str(home), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
            **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
               for what, value in (("NAME", "t"), ("EMAIL", "t@example.invalid"))}})
        change.start()
        cls.addClassCleanup(change.stop)
        cls.addClassCleanup(lambda: quietly("gpgconf", "--homedir", str(home), "--kill", "all"))
        cls.keys = {}
        for name, lasts, *when in (("ours", "never"), ("theirs", "never"), ("old", "1y", *THEN)):
            quietly("gpg", "--batch", *when, "--pinentry-mode", "loopback", "--passphrase", "",
                    "--quick-gen-key", f"{name}@example.invalid", "ed25519", "sign", lasts)
            cls.keys[name] = quietly("gpg", "--export", f"{name}@example.invalid")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.into = Path(folder.name) / "repository", Path(folder.name) / "into"
        self.into.mkdir()
        for name in ("dev/scripts", "dev/tools"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name, text in {"VERSION": "0.0.1\n", "run": "#!/bin/sh\n", "install.config.template": "A=\n",
                           "CHANGELOG.md": "# Changelog\n\nWhat this is.\n\n", "site/index.html": "<h1>LMconman</h1>\n",
                           "site/manual.html": "<!-- title -->\n<!-- contents -->\n<!-- manual -->\n", "site/style.css": "",
                           "docs/manual.md": "# Manual\n\n## Installing\n",
                           "install/program.txt": "VERSION\nCHANGELOG.md\nrun\ninstall\ndb\n", "db/schema.sql": "-- none\n",
                           ".gitignore": "/dist/\n/repo/\n"}.items():
            self.write(name, text)
        self.write("lib/lmcm/__init__.py", "")
        shutil.copy(ROOT / "lib" / "lmcm" / "releases.py", self.root / "lib" / "lmcm")
        shutil.copy(ROOT / "Makefile", self.root)
        shutil.copytree(ROOT / "lib" / "web", self.root / "lib" / "web")
        (self.root / "run").chmod(0o755)
        self.key = self.root / "install" / "release-key.gpg"
        self.key.write_bytes(self.keys["ours"])
        self.git("init", "-q", "-b", "main")
        self.commit("The first of it")

    def write(self, name: str, text: str):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def read(self, name: str) -> str:
        return (self.root / name).read_text()

    def git(self, *arguments) -> str:
        return quietly("git", "-C", str(self.root), *arguments).decode()

    def commit(self, subject: str):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", subject)

    def run_it(self, command: str, *arguments) -> tuple[int, str]:
        """Runs a script of dev/scripts/, or make or a tool, and gives its exit status
        and all it printed."""
        line = {"make": ["make", "--no-print-directory"], "archive": ["python3", "dev/tools/archive.py"]}.get(
            command, [f"dev/scripts/{command}.sh"])
        ran = subprocess.run([*line, *arguments], cwd=self.root, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return ran.returncode, ran.stdout

    def done(self, *arguments) -> str:
        status, said = self.run_it(*arguments)
        self.assertEqual(status, 0, said)
        return said

    def refused(self, says: str, *arguments):
        status, said = self.run_it(*arguments)
        self.assertNotEqual(status, 0, said)
        self.assertIn(says, said)

    def summarize(self, text: str):
        self.assertIn(PLACEHOLDER, self.read("CHANGELOG.md"))
        self.write("CHANGELOG.md", self.read("CHANGELOG.md").replace(PLACEHOLDER, text))

    def open(self, version: str):
        self.done("bump-version", version)
        self.summarize(f"What {version} brings.")
        self.commit(f"Version {version}")

    def sign(self, version: str):
        self.done("make", "sign")
        self.commit(f"Sign {version}")

    def release(self, version: str):
        """Every step of dev/RELEASING.md that a tag needs."""
        self.open(version)
        self.sign(version)
        tag = ("p" if "-" in version else "v") + version
        self.done("check-release", tag)
        self.git("tag", tag)

    # bump-version.sh and changelog-section.sh

    def test_two_releases_each_list_their_own_commits_newest_section_first(self):
        self.release("0.0.1")
        self.commit("A thing added")
        self.release("0.0.2")
        self.assertRegex(self.done("changelog-section", "0.0.2"),
                         r"^## \[0\.0\.2\] - \d{4}-\d\d-\d\d\n\nWhat 0\.0\.2 brings\.\n\n### Commits\n\n- \(\w{7}\) A thing added\n$")
        self.assertEqual(self.done("changelog-section", "0.0.2", "--notes"), "What 0.0.2 brings.\n")
        text = self.read("CHANGELOG.md")
        places = [text.index(part) for part in (
            "What this is.", "## [0.0.2]", "## [0.0.1]", "[0.0.2]: https://", "[0.0.1]: https://")]
        self.assertEqual(places, sorted(places))
        self.assertTrue(text.endswith("LMconman/releases/tag/v0.0.1\n"), text)
        self.assertEqual(self.read("VERSION"), "0.0.2\n")

    def test_opened_again_it_adds_the_new_commits_and_keeps_the_rest(self):
        self.release("0.0.1")
        self.commit("One thing")
        self.done("bump-version", "0.0.2")
        self.summarize("Written by hand.\n\n- With \\t in it.")
        self.write("CHANGELOG.md", re.sub(r"(## \[0\.0\.2\] - ).*", r"\g<1>2020-01-01", self.read("CHANGELOG.md")))
        self.commit("Another thing with \\n in it")
        before = self.done("changelog-section", "0.0.1")
        self.done("bump-version", "0.0.2")
        said = self.done("changelog-section", "0.0.2")
        for part in ("Written by hand.\n\n- With \\t in it.\n\n### Commits\n\n", ") One thing\n", ") Another thing with \\n in it\n"):
            self.assertEqual(said.count(part), 1, said)
        self.assertNotIn("2020-01-01", said)
        self.assertEqual(self.done("changelog-section", "0.0.1"), before)
        again = self.read("CHANGELOG.md")
        self.assertEqual((again.count("## [0.0.2]"), again.count("[0.0.2]: "), again.count("\n---\n")), (1, 1, 2))

    def test_a_dry_run_changes_nothing(self):
        self.assertIn("The first of it", self.done("bump-version", "0.0.2", "--dry-run"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_section_missing_or_not_written_is_refused(self):
        self.refused("no '## [0.0.1]' section", "changelog-section", "0.0.1")
        self.done("bump-version", "0.0.1")
        self.refused("placeholder", "changelog-section", "0.0.1")
        self.summarize("")
        self.refused("nothing is written", "changelog-section", "0.0.1")
        self.refused("no '## [0.0.10]' section", "changelog-section", "0.0.10")

    def test_what_cannot_be_opened(self):
        self.release("0.0.2")
        self.commit("More")
        self.refused("tagged already", "bump-version", "0.0.2")
        self.refused("is before 0.0.2", "bump-version", "0.0.1")
        self.refused("is before 0.0.2", "bump-version", "0.0.2-beta1")
        for wrong in ("v0.0.3", "0.0.3~beta1", "0.0", "0.0.3-beta", ""):
            self.refused("give a version", "bump-version", wrong)
        self.done("bump-version", "0.0.10")

    # check-release.sh and check-migrations.sh

    def test_the_tag_has_to_be_this_versions_and_of_its_kind(self):
        self.release("0.0.1")
        for tag in ("v0.0.2", "p0.0.1", "0.0.1-pre", "0.0.1"):
            self.refused("which is tagged v0.0.1", "check-release", tag)
        self.commit("More")
        self.release("0.0.2-beta1")
        self.done("check-release", "0.0.2-beta1-pre")
        for tag in ("v0.0.2-beta1", "v0.0.2", "p0.0.2"):
            self.refused("which is tagged p0.0.2-beta1", "check-release", tag)

    def test_it_is_not_ready_until_all_of_it_is(self):
        self.done("bump-version", "0.0.1")
        self.refused("not committed", "check-release", "v0.0.1")
        self.commit("Opened")
        self.refused("placeholder", "check-release", "v0.0.1")
        self.summarize("What it brings.")
        self.commit("Written")
        self.refused("make sign, and commit it", "check-release", "v0.0.1")
        self.done("make", "sign")
        self.refused("not committed", "check-release", "v0.0.1")
        self.commit("Signed")
        self.done("check-release", "v0.0.1")
        self.git("rm", "-q", "--cached", "site/index.html")
        self.write(".gitignore", self.read(".gitignore") + "/site\n")
        self.commit("The website is here, and not in git")
        self.refused("site/index.html is not in the last commit", "check-release", "v0.0.1")

    def test_migrations(self):
        self.release("0.0.1")
        self.write("db/migrations/0.0.2.sql", "SELECT 1;")
        self.commit("Changes the database")
        self.release("0.0.2")
        self.write("db/migrations/0.0.4.sql", "SELECT 1;")
        self.commit("Too early")
        self.open("0.0.3")
        self.refused("a migration for 0.0.4", "check-migrations")
        (self.root / "db/migrations/0.0.4.sql").unlink()
        self.done("check-migrations")
        self.write("db/migrations/0.0.2.sql", "SELECT 2;")
        self.refused("released in v0.0.2 and has changed", "check-migrations")
        (self.root / "db/migrations/0.0.2.sql").unlink()
        self.refused("released in v0.0.2 and has changed", "check-migrations")
        self.write("db/migrations/0.0.2.sql", "SELECT 1;")
        self.write("db/migrations/0.0.1.sql", "SELECT 1;")
        self.commit("Too late")
        self.refused("for 0.0.1 belongs to a version already released", "check-migrations")

    def test_on_the_tag_itself_migrations_are_held_against_the_one_before(self):
        self.release("0.0.1")
        self.write("db/migrations/0.0.2.sql", "SELECT 1;")
        self.commit("Changes the database")
        self.release("0.0.2")
        self.assertIn("as they were in v0.0.1", self.done("check-release", "v0.0.2"))

    # archive.py

    def test_the_archive_has_what_the_list_names_and_nothing_else(self):
        self.open("0.0.1")
        self.write("run", "changed since, and not committed")
        self.done("make")
        with tarfile.open(self.root / "dist" / "lmconman-0.0.1.tar") as opened:
            files = {entry.name: entry for entry in opened if entry.isreg()}
            self.assertEqual(sorted(files), [f"lmconman-0.0.1/{name}" for name in (
                "CHANGELOG.md", "VERSION", "db/schema.sql", "install.config.template", "install/program.txt",
                "install/release-key.gpg", "run")])
            run = files["lmconman-0.0.1/run"]
            self.assertEqual((opened.extractfile(run).read(), run.mode), (b"#!/bin/sh\n", 0o755))

    def test_a_clone_of_the_tag_gives_the_archive_that_was_signed(self):
        """What the workflow does: later commits and another day change nothing."""
        self.release("0.0.1")
        self.write("dev/notes", "not in the archive")
        self.commit("Something else")
        clone = self.into / "clone"
        quietly("git", "clone", "-q", "--branch", "v0.0.1", str(self.root), str(clone))
        self.root = clone
        self.done("check-release", "v0.0.1")

    def test_only_what_is_committed_is_signed(self):
        self.open("0.0.1")
        self.write("run", "changed")
        self.refused("run", "make", "sign")
        self.write("run", "#!/bin/sh\n")
        self.write("install/brought", "new")
        self.refused("install/brought", "make", "sign")
        self.assertFalse((self.root / "dev/signatures").exists())

    def test_a_change_after_signing_is_refused(self):
        self.open("0.0.1")
        self.sign("0.0.1")
        self.write("run", "#!/bin/sh\necho more\n")
        self.commit("One more thing")
        self.refused("is not good for what HEAD holds", "check-release", "v0.0.1")
        self.refused("is not good for what HEAD holds", "make", "repo")
        self.assertFalse((self.root / "repo").exists())

    def test_without_the_key_or_with_anothers_nothing_is_signed(self):
        self.key.unlink()
        self.open("0.0.1")
        self.refused("release-key.gpg is not there", "make", "sign")

    # the update repository, and an installation that asks it

    def asked(self, current: str) -> list[releases.Release]:
        with self.served():
            return releases.later_than(current)

    def served(self):
        """What the website has is repo/."""
        def get(name):
            file = self.root / "repo" / "releases" / name
            if not file.exists():
                raise releases.Unavailable(f"the website has no {name}")
            return file.read_bytes()
        return mock.patch.multiple(releases, _get=get)

    def fetched(self, version: str) -> Path:
        self.opened = Path(tempfile.mkdtemp(dir=self.into))
        with self.served(), mock.patch.object(releases.check_signature, "__defaults__", (self.key,)):
            return releases.fetch(releases.Release(version, ""), self.opened)

    def not_fetched(self, says: str, version: str):
        """That fetch refuses it, and has opened it only if its signature is good."""
        with self.assertRaises(releases.Unavailable) as raised:
            self.fetched(version)
        self.assertIn(says, str(raised.exception))
        opened = [entry for entry in self.opened.iterdir() if entry.is_dir()]
        self.assertEqual(bool(opened), "does not hold" in says)

    def test_an_installation_finds_opens_and_reads_of_every_later_release(self):
        for version in ("0.0.1", "0.0.2", "0.0.3-beta1", "0.0.10"):
            self.commit(f"For {version}")
            self.release(version)
        self.done("make", "pages")
        self.assertEqual(sorted(str(file.relative_to(self.root / "repo")) for file in (self.root / "repo").rglob("*.*")
                                if "app" not in file.relative_to(self.root / "repo").parts),
                         ["index.html", "manual/index.html", "manual/installing.html", "releases/index.json", "releases/lmconman-0.0.10.tar", "releases/lmconman-0.0.10.tar.asc", "style.css"])
        self.assertEqual([(r.version, r.notes) for r in self.asked("0.0.1")],
                         [("0.0.10", "What 0.0.10 brings."), ("0.0.2", "What 0.0.2 brings.")])
        self.assertEqual([r.version for r in self.asked("0.0.3-beta1")], ["0.0.10"])
        self.assertEqual(self.asked("0.0.10"), [])
        opened = self.fetched("0.0.10")
        self.assertEqual((opened / "VERSION").read_text(), "0.0.10\n")
        self.assertTrue(os.access(opened / "run", os.X_OK))

    def test_a_prerelease_is_never_in_the_repository(self):
        self.release("0.0.2-beta1")
        self.refused("the repository never offers", "make", "repo")

    def publish_the_website(self, event: str = "push") -> bool:
        """The steps of pages.yml, run as it has them, each in a shell of its own, and
        whether its first job let the others run."""
        workflow = (ROOT / ".github/workflows/pages.yml").read_text()
        steps = [re.sub("^          ", "", step, flags=re.M)
                 for step in re.findall(r"        run: \|\n((?:          .*\n|\n)+)", workflow)]
        self.assertEqual(len(steps), 2)
        self.assertIn("  build:\n    needs: check\n    if: needs.check.outputs.publish == 'yes'\n", workflow)
        self.assertIn("  deploy:\n    needs: build\n", workflow)
        output = self.into / "output"
        output.write_text("")

        def run(script: str):
            ran = subprocess.run(["bash", "-e", "-c", script], cwd=self.root, capture_output=True, text=True,
                                 env={**os.environ, "GITHUB_EVENT_NAME": event, "GITHUB_OUTPUT": str(output)})
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

        run(steps[0])
        said = output.read_text()
        self.assertIn(said, ("publish=yes\n", "publish=no\n"))
        if said == "publish=no\n":
            return False
        run(steps[1])
        run("make site")
        return True

    def test_the_website_is_left_to_a_release_that_is_signed_and_not_tagged_yet(self):
        self.release("0.0.1")
        self.commit("More")
        self.open("0.0.2")
        self.assertTrue(self.publish_the_website())
        shutil.rmtree(self.root / "repo")
        self.git("worktree", "remove", "--force", ".release")
        self.sign("0.0.2")
        self.assertFalse(self.publish_the_website())
        self.assertFalse((self.root / "repo").exists())
        self.assertTrue(self.publish_the_website("workflow_dispatch"))
        self.assertEqual([r.version for r in self.asked("0.0.0")], ["0.0.1"])
        shutil.rmtree(self.root / "repo")
        self.git("worktree", "remove", "--force", ".release")
        self.git("tag", "v0.0.2")
        self.assertTrue(self.publish_the_website())
        self.assertEqual([r.version for r in self.asked("0.0.0")], ["0.0.2", "0.0.1"])

    def test_the_website_is_not_left_to_a_prerelease(self):
        self.release("0.0.1")
        self.commit("More")
        self.open("0.0.2-beta1")
        self.sign("0.0.2-beta1")
        self.assertTrue(self.publish_the_website())

    def test_before_the_first_release_the_website_goes_up_with_no_release(self):
        self.release("0.0.2-beta1")
        self.publish_the_website()
        self.assertEqual(self.read("repo/index.html"), "<h1>LMconman</h1>\n")
        self.assertEqual(self.asked("0.0.2-beta1"), [])
        self.assertEqual([file.name for file in (self.root / "repo" / "releases").iterdir()], ["index.json"])

    def test_the_websites_workflow_publishes_the_last_release_and_not_what_came_since(self):
        self.release("0.0.9")
        self.commit("More")
        self.release("0.0.10")
        self.write("run", "not released")
        self.write("site/index.html", "<h1>New</h1>\n")
        self.commit("Unreleased")
        self.open("0.0.11")
        self.publish_the_website()
        self.assertEqual([r.version for r in self.asked("0.0.1")], ["0.0.10", "0.0.9"])
        self.assertEqual((self.fetched("0.0.10") / "run").read_text(), "#!/bin/sh\n")
        self.assertEqual(self.read("repo/index.html"), "<h1>New</h1>\n")

    def test_only_an_archive_signed_by_the_key_and_unchanged_is_opened(self):
        self.release("0.0.1")
        self.done("make", "repo")
        out = self.root / "repo" / "releases"
        made, signature = out / "lmconman-0.0.1.tar", out / "lmconman-0.0.1.tar.asc"
        whole, good = made.read_bytes(), signature.read_bytes()
        refusal = "is not signed by LMconman's key, or was changed since"
        theirs = quietly("gpg", "--batch", "--local-user", "theirs@example.invalid", "--armor", "--detach-sign",
                         "--output", "-", str(made))
        for bad in (theirs, b"", b"not a signature"):
            signature.write_bytes(bad)
            self.not_fetched(refusal, "0.0.1")
        signature.write_bytes(good)
        made.write_bytes(whole + b"\0")
        self.not_fetched(refusal, "0.0.1")
        made.write_bytes(whole)
        self.fetched("0.0.1")
        made.rename(out / "lmconman-0.0.9.tar")
        signature.rename(out / "lmconman-0.0.9.tar.asc")
        self.not_fetched("does not hold LMconman 0.0.9", "0.0.9")
        (out / "lmconman-0.0.9.tar.asc").unlink()
        self.not_fetched("has no lmconman-0.0.9.tar.asc", "0.0.9")

    def test_an_expired_key_is_not_a_signed_release(self):
        self.release("0.0.1")
        self.done("make", "repo")
        made = self.root / "repo" / "releases" / "lmconman-0.0.1.tar"
        made.with_name(made.name + ".asc").write_bytes(quietly(
            "gpg", "--batch", *THEN, "--local-user", "old@example.invalid", "--armor", "--detach-sign", "--output", "-", str(made)))
        self.key.write_bytes(self.keys["old"])
        self.not_fetched("is not signed by LMconman's key", "0.0.1")

    def test_with_two_keys_in_the_file_the_first_signs_and_either_is_accepted(self):
        self.key.write_bytes(self.keys["theirs"] + self.keys["ours"])
        self.release("0.0.1")
        self.done("make", "repo")
        for accepted in (self.keys["ours"] + self.keys["theirs"], self.keys["theirs"]):
            self.key.write_bytes(accepted)
            self.fetched("0.0.1")
        self.key.write_bytes(self.keys["ours"])
        self.not_fetched("is not signed by LMconman's key", "0.0.1")

    def test_an_index_that_is_not_one_says_so(self):
        for wrong in (b"", b"<html>", b"3", b"{}", b'{"releases": [{"version": "0.0.2"}]}', b'{"releases": [{"version": "x", "notes": ""}]}',
                      b'{"releases": [{"version": "0.0.2", "notes": null}]}'):
            with mock.patch.object(releases, "_get", lambda name: wrong), self.assertRaises(releases.Unavailable, msg=wrong):
                releases.later_than("0.0.1")

    def test_notes_cannot_steer_a_terminal(self):
        self.assertEqual(releases.readable("\n\nOne \x1b[31mthing\x1b[0m.\r\n\r\n- Another.\n"), "One [31mthing[0m.\n\n- Another.")


class WebsiteTest(unittest.TestCase):
    """The website built from this tree, and from copies of it with something wrong."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.out = Path(folder.name) / "tree", Path(folder.name) / "out"
        for name in ("site", "lib/web", "dev/tools"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "docs").mkdir()
        shutil.copy(ROOT / "docs" / "manual.md", self.root / "docs")

    def build(self) -> tuple[int, str]:
        ran = subprocess.run(["node", "dev/tools/build_site.mjs", str(self.out)], cwd=self.root, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return ran.returncode, ran.stdout

    def add(self, name: str, text: str):
        with open(self.root / name, "a") as file:
            file.write(text)

    def refused(self, says: str):
        status, said = self.build()
        self.assertEqual(status, 1, said)
        self.assertIn(says, said)

    def manual(self) -> dict[str, str]:
        """The manual's pages in their order, each found by the one before it: its file's
        name, and its own text, without the links around it."""
        pages, name = {}, "index.html"
        while name:
            self.assertNotIn(name, pages)
            page = (self.out / "manual" / name).read_text()
            pages[name] = re.sub(r"<nav\b.*?</nav>", "", page[page.index("<main>"):page.index("</main>")], flags=re.S)
            after = re.search(r'rel="next" href="([^"]*)"', page)
            name = after and after[1]
        return pages

    def test_the_manuals_pages_have_all_of_the_manual_one_for_each_section(self):
        status, said = self.build()
        self.assertEqual(status, 0, said)
        pages = self.manual()
        self.assertEqual(set(pages), {file.name for file in (self.out / "manual").iterdir()})
        source = (ROOT / "docs" / "manual.md").read_text()
        titles = re.findall(r"^#{1,3} (.*)$", re.sub(r"^( *)```.*?^ *```$", "", source, flags=re.M | re.S), flags=re.M)
        self.assertEqual([unescape(t) for p in pages.values() for t in re.findall(r"<h1>(.*?)</h1>", p)], titles)
        self.assertEqual(len(pages), len(titles))
        page = "".join(pages.values())
        blocks = re.findall(r"^( *)```\w*\n(.*?)^ *```$", source, flags=re.M | re.S)
        shown = [unescape(text) for text in re.findall(r"<pre><code>(.*?)</code></pre>", page, flags=re.S)]
        self.assertEqual(shown, [re.sub(f"^{indent}", "", text, flags=re.M).rstrip("\n") for indent, text in blocks])
        self.assertGreater(len(shown), 10)
        prose = re.sub(r"^( *)```.*?^ *```$", "", source, flags=re.M | re.S)
        words = lambda text: re.findall(r"\w+", text)  # noqa: E731
        main = re.sub(r"<pre>.*?</pre>", "", page, flags=re.S)
        prose = re.sub(r"\]\([^)]*\)", "", re.sub(r"^ *\d+\. ", "", prose, flags=re.M))
        self.assertEqual(words(unescape(re.sub(r"<[^>]+>", " ", main))), words(prose))

    def test_it_has_the_apps_own_themes_and_asks_nothing_of_anyone_else(self):
        self.build()
        self.assertEqual((self.out / "app" / "themes.css").read_bytes(), (ROOT / "lib/web/themes.css").read_bytes())
        for name in ("index.html", "manual/index.html", "manual/installing.html"):
            loads = re.findall(r"<(?:img|script|link)\b[^>]*\b(?:src|href)=\"([^\"]*)\"", (self.out / name).read_text())
            self.assertTrue(loads)
            self.assertEqual([address for address in loads if "//" in address], [])

    def test_the_file_the_directions_download_is_attached_to_every_release(self):
        attached = re.search(r"          files: \|\n((?: {12}.*\n)+)", (ROOT / ".github/workflows/release.yml").read_text())[1].split()
        for name in ("docs/manual.md", "site/index.html"):
            files = re.findall(r"curl \S+ https://github\.com/ozankiratli/LMconman/releases/latest/download/([^\s<]+)", (ROOT / name).read_text())
            self.assertEqual(len(files), 1, name)
            self.assertIn("dist/" + files[0], attached)

    def test_a_link_that_leads_nowhere_is_refused(self):
        self.add("docs/manual.md", "\n\nSee [it](#no-such-section).\n")
        self.refused("#no-such-section, which names no section")

    def test_a_link_to_a_section_that_was_renamed_is_refused(self):
        manual = self.root / "docs" / "manual.md"
        text = manual.read_text()
        self.build()
        manual.write_text(text.replace("### Manual Install", "### Another Name"))
        self.refused("index.html: manual/manual-install.html is not there")
        manual.write_text(text.replace("#### 3. Answer the questions", "#### 3. Answer them"))
        self.refused("index.html: manual/installer-recommended.html#3-answer-the-questions names no section")

    def test_a_picture_that_is_missing_is_refused(self):
        (self.root / "site" / "images" / "chat-light.webp").unlink()
        self.refused("images/chat-light.webp is not there")


class VersionsTest(unittest.TestCase):
    def test_versions_sort_with_a_prerelease_before_its_release(self):
        names = ["0.0.1", "0.0.2-beta1", "0.0.2-beta2", "0.0.2-beta10", "0.0.2-rc1", "0.0.2", "0.0.10", "0.1.0", "1.0.0"]
        self.assertEqual(sorted(reversed(names), key=releases.order), names)


class ThisTreeTest(unittest.TestCase):
    def test_git_ignores_nothing_a_release_needs(self):
        for name in ("site/index.html", "site/images/chat-dark.webp", "dev/signatures/lmconman-0.0.1.tar.asc", "install/release-key.gpg", "lib/new.py"):
            ran = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", name])
            self.assertEqual(ran.returncode, 1, name)

    def test_this_version_has_its_section_and_no_later_migration(self):
        """All that a release asks but the notes, which may still be unwritten. 0.0.0 is
        what there is before the first version is begun, and has no section."""
        name = (ROOT / "VERSION").read_text().strip()
        if name != "0.0.0":
            self.assertIn(f"## [{name}] - ", (ROOT / "CHANGELOG.md").read_text())
        for file in (ROOT / "db" / "migrations").glob("*.sql"):
            self.assertLessEqual(releases.order(file.stem), releases.order(name), file.name)


if __name__ == "__main__":
    unittest.main()
