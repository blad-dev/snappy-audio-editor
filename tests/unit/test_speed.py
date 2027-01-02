"""scripts/speed.py: what counts as worse than the last release."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import speed


def slower(old: list[float], new: list[float]) -> bool:
    (row,) = speed.compare({"P6 Play, ms": old}, {"P6 Play, ms": new})
    return row.more


def test_slower_is_what_took_clearly_longer_in_every_round() -> None:
    assert slower([10, 11, 12], [15, 16, 14])
    assert not slower([10, 11, 12], [15, 16, 11.5])  # one round was as fast: the computer was busy in the others
    assert not slower([10, 11, 12], [12.5, 12.6, 12.7])  # a little
    assert not slower([0.1, 0.1, 0.1], [0.5, 0.6, 0.5])  # nobody feels it
    assert not slower([15, 16, 14], [10, 11, 12])


def test_a_little_more_memory_is_nothing() -> None:
    for more, told in ((12.0, False), (14.0, True)):
        (row,) = speed.compare({"P9 engine, MB": [10.0, 10.1]}, {"P9 engine, MB": [more, more + 0.1]})
        assert row.more is told


def test_what_only_one_of_the_two_has_is_left_out() -> None:
    assert speed.compare({"P6 Play, ms": [1.0]}, {"P5 Graph, ms": [9.0]}) == []


def test_waits_the_engines_times_and_memory_are_compared() -> None:
    def row(limit: str, what: str, unit: str = "ms") -> dict[str, object]:
        return {"id": limit, "what": what, "value": 3, "unit": unit}

    rows = [
        row("P6", "Play"),
        row("P4", "Standard on a 3 s clip, the model's own time (info)"),
        row("P1", "of that in Python (info)"),
        row("P7", "longest main-thread work but one (bridge) of 17725"),
        row("P12", "editor-core.js", "KB"),
        row("P9", "engine's own memory when idle (info)", "MB"),
        row("P9", "JS heap growth, 500 switches, Anki alone (info)", "MB"),
    ]
    assert list(speed.measured(rows)) == [
        "P6 Play, ms",
        "P4 Standard on a 3 s clip, the model's own time (info), ms",
        "P9 engine's own memory when idle (info), MB",
    ]


def test_the_table_begins_with_what_is_slower() -> None:
    rows = speed.compare({"a, ms": [1.0, 1.0], "b, ms": [10.0, 10.0]}, {"a, ms": [1.0, 1.0], "b, ms": [20.0, 21.0]})
    lines = speed.table(rows, "v1", "a Mac").splitlines()
    assert lines[0] == "### Speed and memory on a Mac: 1 of 2 worse than v1"
    assert lines[4] == "| b, ms | 10.0 | 20.5 | **worse** |"


def test_the_last_release_is_built_as_it_was_then() -> None:
    """Its build script names its own files: with today's, a file that came later could not be found."""
    assert {"addon", "contracts", "ui/src", "ui/build.mjs"} <= set(speed.PARTS)
