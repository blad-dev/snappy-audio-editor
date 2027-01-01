"""Anki's, Python's and Qt's versions stand where they come from, and nowhere else another (scripts/versions.py)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import versions


def test_every_version_is_that_of_its_source() -> None:
    assert versions.wrong() == [], "`dev.py versions` writes the table; the other places are changed by hand"


def test_another_version_and_a_lost_place_are_told(monkeypatch) -> None:
    read = versions.read
    texts = {"README.md": read("README.md").replace("Anki 25.09 or newer", "Anki 24.11 or newer"), "AGENTS.md": ""}
    monkeypatch.setattr(versions, "read", lambda path: texts.get(path, read(path)) if path != "AGENTS.md" else "")
    told = versions.wrong()
    assert any("24.11" in each for each in told)
    assert sum("AGENTS.md" in each and "nothing" in each for each in told) == 2
