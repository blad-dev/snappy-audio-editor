"""How the long working day (tests/e2e/test_long_day.py) tells a leak from ups and downs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tests.e2e import long_day

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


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


def test_a_sound_output_that_stays_is_told_once_with_the_step_that_left_it() -> None:
    there: set[int] = set()
    left = long_day.Leftovers(lambda: set(there))
    left.watch(lambda: "nothing yet")
    there |= {1, 2}
    left.watch(lambda: "a new clip")
    there.add(3)
    left.watch(lambda: "another note")
    there.remove(2)  # its page was only closing
    assert left.tell() == ["SOUND OUTPUT LEFT 1, a new clip", "SOUND OUTPUT LEFT 3, another note"]
    there.add(2)  # the number of a new one
    left.watch(lambda: "Play")
    assert left.tell() == ["SOUND OUTPUT LEFT 2, Play"]
    assert left.tell() == []


@pytest.mark.skipif(sys.platform != "linux", reason="its numbers come from /proc")
def test_only_memory_of_the_size_of_a_sound_output_that_no_page_has_counts() -> None:
    before = long_day.orphans()
    paths = [Path(f"/dev/shm/snappy-test-{os.getpid()}-{size}") for size in (4144, 4096)]
    files = []
    try:
        for path in paths:
            path.write_bytes(bytes(int(path.name.rpartition("-")[2])))
            files.append(path.open("rb"))
        assert long_day.orphans() - before == {paths[0].stat().st_ino}
    finally:
        for file in files:
            file.close()
        for path in paths:
            path.unlink(missing_ok=True)
    assert long_day.orphans() == before
