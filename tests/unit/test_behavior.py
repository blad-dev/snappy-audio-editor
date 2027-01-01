"""docs/spec/BEHAVIOR.md is the one document of what the add-on does: every number that is named anywhere is in it."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import settings_table  # noqa: E402

NAMED = re.compile(r"\bF-[A-Z]{3}-\d{2}[a-z]?\b|\bSPEC C\d+\b")


def missing(text: str, document: str) -> set[str]:
    there = set(re.findall(r"(?m)^- \*\*(F-[A-Z]+-\d+a?|C\d+)[:.]", document))
    return {name.removeprefix("SPEC ") for name in NAMED.findall(text)} - there


def test_every_number_in_the_code_is_a_behavior_of_today() -> None:
    document = settings_table.DOCUMENT.read_text("utf-8")
    assert missing("as SPEC C999 and F-TB-01 say, F-GRA-99", document.replace("**C1.", "")) == {"C999", "F-GRA-99"}
    listed = ["git", "ls-files", "addon", "ui/src", "ui/test", "engine/crates", "scripts", "tests", "docs"]
    paths = subprocess.run(listed, cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    lost = {}
    for path in paths:
        if not path.endswith((".py", ".ts", ".rs", ".md", ".js")) or path == "tests/unit/test_behavior.py":
            continue
        if names := missing((ROOT / path).read_text("utf-8"), document):
            lost[path] = names
    assert lost == {}


def test_every_area_has_its_numbers_once() -> None:
    names = re.findall(r"(?m)^- \*\*(F-[A-Z]+-\d+a?|C\d+)[:.]", settings_table.DOCUMENT.read_text("utf-8"))
    assert len(names) == len(set(names))
    numbers = sorted(int(name[1:]) for name in names if name.startswith("C"))
    assert numbers == list(range(1, len(numbers) + 1)), "a C number is missing: they stay for ever"


def test_the_table_of_settings_is_todays() -> None:
    assert settings_table.main(only_check=True) == 0
