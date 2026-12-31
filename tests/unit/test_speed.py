"""scripts/speed.py: what counts as slower than the last release."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import speed


def slower(old: list[float], new: list[float]) -> bool:
    (row,) = speed.compare({"P6 Play": old}, {"P6 Play": new})
    return row.slower


def test_slower_is_what_took_clearly_longer_in_every_round() -> None:
    assert slower([10, 11, 12], [15, 16, 14])
    assert not slower([10, 11, 12], [15, 16, 11.5])  # one round was as fast: the computer was busy in the others
    assert not slower([10, 11, 12], [12.5, 12.6, 12.7])  # a little
    assert not slower([0.1, 0.1, 0.1], [0.5, 0.6, 0.5])  # nobody feels it
    assert not slower([15, 16, 14], [10, 11, 12])


def test_what_only_one_of_the_two_has_is_left_out() -> None:
    assert speed.compare({"P6 Play": [1.0]}, {"P5 Graph": [9.0]}) == []


def test_the_waits_of_a_user_and_the_engines_times_are_compared() -> None:
    def row(limit: str, what: str, unit: str = "ms") -> dict[str, object]:
        return {"id": limit, "what": what, "value": 3, "unit": unit}

    rows = [
        row("P6", "Play"),
        row("P4", "Standard on a 3 s clip, the model's own time (info)"),
        row("P1", "of that in Python (info)"),
        row("P7", "longest main-thread work but one (bridge) of 17725"),
        row("P12", "editor-core.js", "KB"),
    ]
    assert list(speed.times(rows)) == ["P6 Play", "P4 Standard on a 3 s clip, the model's own time (info)"]


def test_the_table_begins_with_what_is_slower() -> None:
    rows = speed.compare({"a": [1.0, 1.0], "b": [10.0, 10.0]}, {"a": [1.0, 1.0], "b": [20.0, 21.0]})
    lines = speed.table(rows, "v1", "a Mac").splitlines()
    assert lines[0] == "### Speed on a Mac: 1 of 2 slower than v1"
    assert lines[4] == "| b | 10.0 | 20.5 | **slower** |"
