"""Repository hygiene: English only, no personal absolute paths, scripts executable."""
import os
import re
import unittest
from pathlib import Path

from helpers import REPO

CYRILLIC = re.compile("[\u0400-\u04FF]")
HOME_PATH = re.compile(r"/(Users|home)/[A-Za-z0-9_.-]+/")
SKIP_DIRS = {".git", "__pycache__", "runs"}


def text_files():
    for path in REPO.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        try:
            yield path, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


class HygieneTests(unittest.TestCase):
    def test_no_cyrillic_anywhere(self):
        offenders = [str(p.relative_to(REPO)) for p, text in text_files() if CYRILLIC.search(text)]
        self.assertEqual(offenders, [])

    def test_no_personal_absolute_paths(self):
        offenders = [str(p.relative_to(REPO)) for p, text in text_files() if HOME_PATH.search(text)]
        self.assertEqual(offenders, [])

    def test_installed_skill_names_no_repository_only_paths_as_its_own(self):
        # install.sh installs only skill/, so an `evals/...` or `examples/...` path in the
        # orchestrator's instructions points at a file that is not there unless the same sentence
        # (or table row) says it lives in the orchestrate repository. Evidence pointers in
        # references/routing.md are not instructions and are not checked.
        path_ref = re.compile(r"`(?:python3 )?(evals|examples)/")
        files = [REPO / "skill" / "SKILL.md", *sorted((REPO / "skill" / "references").glob("harness-*.md"))]
        offenders = []
        for path in files:
            text = " ".join(path.read_text().split())
            for piece in re.split(r"(?<=[.:;|])\s", text):
                if path_ref.search(piece) and "orchestrate repository" not in piece:
                    offenders.append(f"{path.relative_to(REPO)}: {piece}")
        self.assertEqual(offenders, [])
        self.assertFalse((REPO / "skill" / "evals").exists())
        self.assertFalse((REPO / "skill" / "examples").exists())

    def test_scripts_are_executable(self):
        for script in (REPO / "skill" / "scripts").iterdir():
            self.assertTrue(os.access(script, os.X_OK), script.name)
        self.assertTrue(os.access(REPO / "install.sh", os.X_OK))


if __name__ == "__main__":
    unittest.main()
