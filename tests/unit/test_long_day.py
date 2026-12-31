"""How the long working day (tests/e2e/test_long_day.py) tells a leak from ups and downs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tests.e2e import long_day

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import runs


def test_ups_and_downs_are_no_growth_and_neither_is_the_beginning() -> None:
    assert long_day.growth([10, 50, 90, 60, 90, 70, 60, 90, 70, 60]) <= 0


def test_what_never_goes_back_is_growth() -> None:
    assert long_day.growth([100 + 3 * look + (look % 3) * 10 for look in range(30)]) > 40


def test_one_odd_look_is_no_growth() -> None:
    assert long_day.growth([600, 610, 600, 620, 241, 610, 600, 620, 610, 600, 610, 620]) < 20


def test_one_look_says_nothing() -> None:
    assert long_day.growth([7]) == 0


@pytest.mark.skipif(sys.platform != "linux", reason="its numbers come from /proc")
def test_an_open_file_and_a_program_that_was_started_are_seen(tmp_path) -> None:
    import subprocess

    before = long_day.open_files("self")
    with (
        (tmp_path / "open").open("w"),
        subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as it,
    ):
        assert (long_day.open_files("self") - before)[str(tmp_path)] == 1
        assert it.pid in long_day.below(os.getpid())
        it.communicate(b"\n")
    assert it.pid not in long_day.below(os.getpid())
    assert long_day.own_memory_mb("self") > 1


def test_the_living_objects_of_a_module_are_counted() -> None:
    class Kept:
        pass

    kept = [Kept() for _ in range(3)]
    assert long_day.objects([__name__])[f"{__name__}.{Kept.__qualname__}"] == len(kept)


def test_what_is_known_of_it_hides_nothing_else() -> None:
    known = runs.read_known((Path(__file__).resolve().parents[1] / "known-failures.toml").read_text(encoding="utf-8"))
    two = "'objects of the add-on: +696.0, at most 20', 'editors and pages: +186.0, at most 2'"

    def note(wrong: str) -> str | None:
        error = f"AssertionError: after 4320 steps and 492 edited files: [{wrong}]"
        return runs.note_for(
            runs.Failure("tests/e2e/test_long_day.py::test_a_long_day_leaves_nothing_behind", error), known
        )

    pages = "'memory of its pages (MB): +248.7, at most 60'"
    assert note(f"{pages}, {two}")
    assert note(two)
    assert note(pages) is None
    assert note(f"{pages}, 'open files of Anki: +9.0, at most 5', {two}") is None
    assert note(f"{pages}, {two}, 'edit (ms): 50 and then 90'") is None
