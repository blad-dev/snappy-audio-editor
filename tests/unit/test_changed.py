"""What `dev.py changed` tells of a release (scripts/changed.py)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import changed

LOCKS = ("# name version\nlame 3.100 https://x 12\n", '[[package]]\nname = "a"\nversion = "1"\nsource = "r"\n', "{}")


def test_every_kind_of_difference_is_found() -> None:
    old = changed.settings('{"a": 1, "b": 2}') | changed.texts("de", '{"Play": "Spielen", "Gone": "Weg"}')
    new = changed.settings('{"a": 1, "b": 3, "c": 4}') | changed.texts("de", '{"Play": "Abspielen", "New": "Neu"}')
    old |= changed.libraries(*LOCKS)
    new |= changed.libraries(LOCKS[0].replace("3.100", "3.101"), LOCKS[1].replace('"1"', '"2"'), LOCKS[2])
    assert changed.differences(old, new) == {
        "setting: b": "2 → 3",
        "setting: c": "new",
        "text: Gone": "gone",
        "text: New": "new",  # and not its translation again
        "translation: de: Play": "another",
        "library: lame": "3.100 → 3.101",
        "library: crate a": "1 → 2",
    }


def test_a_missing_translation_of_an_old_text_is_told() -> None:
    both = changed.texts("ja", '{"Play": "x"}')
    old, new = both | changed.texts("de", '{"Play": "Spielen"}'), both
    assert changed.differences(old, new) == {"translation: de: Play": "gone"}


def test_how_the_history_is_stored_counts() -> None:
    path = next(iter(changed.STORED))
    text = changed.read("", path)
    now = changed.stored(path, text)
    assert len(now) == len(changed.STORED[path])
    later = changed.stored(path, text.replace("SCHEMA_VERSION = 1", "SCHEMA_VERSION = 2"))
    assert list(changed.differences(now, later)) == ["stored: persistent_undo.py SCHEMA_VERSION"]


def test_only_what_has_its_reason_is_let_through() -> None:
    found = {"text: What [now]?": "new", "text: Other": "new", "picture: linux/dark/a.png": "another"}
    reasons = [
        {"version": "1.0.0b5", "why": "w", "what": ["text: What [now]?", "picture: linux/*/a.png", "text: Idle"]},
        {"version": "1.0.0b4", "why": "older", "what": ["text: *"]},  # came with the release that this is compared with
    ]
    left, explained, idle = changed.judge(found, reasons, "v1.0.0b4")
    assert left == {"text: Other": "new"}
    assert [(why, len(names)) for why, names in explained] == [("w", 2)]
    assert idle == ["text: Idle (w)"]


@pytest.mark.parametrize("left", [{}, {"text: Other": "new"}])
def test_the_report_says_what_nobody_explained(left: changed.Facts) -> None:
    told = changed.report(left, [("why", {"setting: a": "new"})], [], "v1")
    assert f"{1 + len(left)} differences, {len(left)} that nobody explained" in told
    assert "**why**" in told and ("text: Other" in told) == bool(left)
