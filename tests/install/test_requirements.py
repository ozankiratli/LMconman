"""Tests that install/requirements-hashes.txt lists the packages
install/requirements.txt pins, at the same versions, each with a hash. Needs no
network, so it does not say whether the hashes are PyPI's.

    .venv/bin/python tests/install/test_requirements.py
"""

import re
import unittest
from pathlib import Path

INSTALL = Path(__file__).resolve().parent.parent.parent / "install"


def requirements(name: str) -> list[str]:
    """The requirements in the file NAME of install/, each on one line,
    without comments."""
    lines = [line.partition("#")[0].rstrip() for line in (INSTALL / name).read_text().splitlines()]
    return [line.strip() for line in "\n".join(lines).replace("\\\n", " ").splitlines() if line.strip()]


class RequirementsTest(unittest.TestCase):
    def test_both_files_pin_the_same(self):
        pinned = requirements("requirements.txt")
        self.assertTrue(pinned)
        self.assertEqual([line.split()[0] for line in requirements("requirements-hashes.txt")], pinned)

    def test_every_package_has_a_hash(self):
        for line in requirements("requirements-hashes.txt"):
            with self.subTest(line.split()[0]):
                self.assertRegex(line, re.compile(r"^\S+==\S+(\s+--hash=sha256:[0-9a-f]{64})+$"))


if __name__ == "__main__":
    unittest.main()
