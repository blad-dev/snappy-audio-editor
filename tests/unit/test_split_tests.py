"""The scenarios in parts (scripts/split_tests.py): each runs once, and no part takes much longer than the others."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import split_tests

TIMES = {"slow": 30.0, "slower": 40.0, "slowest": 60.0}
TESTS = [*TIMES, *(f"quick{number}" for number in range(100))]


@pytest.mark.parametrize("count", [1, 2, 3, 7])
def test_every_test_is_in_one_part_whatever_the_order(count: int) -> None:
    parts = [split_tests.part(TESTS, f"{number}/{count}", TIMES) for number in range(1, count + 1)]
    assert sorted(test for part in parts for test in part) == sorted(TESTS)
    assert parts == [split_tests.part(reversed(TESTS), f"{number}/{count}", TIMES) for number in range(1, count + 1)]


def test_the_parts_take_about_the_same_time() -> None:
    seconds = [
        sum(TIMES.get(test, split_tests.USUAL) for test in split_tests.part(TESTS, f"{number}/3", TIMES))
        for number in (1, 2, 3)
    ]
    assert max(seconds) - min(seconds) < 2


@pytest.mark.parametrize("wrong", ["0/3", "4/3"])
def test_a_part_that_is_none_fails(wrong: str) -> None:
    with pytest.raises(ValueError, match="no part"):
        split_tests.part(TESTS, wrong, TIMES)


def test_the_times_are_read_from_pytests_own_list() -> None:
    output = "1.50s call     tests/a.py::b[x y]\n0.60s setup    tests/a.py::b[x y]\n0.10s call     tests/a.py::c\n"
    assert split_tests.measured(output) == {"tests/a.py::b[x y]": 2.1}


def test_what_is_most_likely_to_fail_runs_first_and_the_rest_keeps_its_order():
    tests = [f"tests/e2e/{name}" for name in ("c.py::z", "safe.py::a", "b.py::new[1]", "c.py::weak[x]", "a.py::y")]
    order = split_tests.likely_first(tests, weak={"weak"}, changed={"tests/e2e/b.py::new"}, guards={"safe.py"})
    assert [test.rpartition("/")[2] for test in order] == [
        "c.py::weak[x]",
        "b.py::new[1]",
        "safe.py::a",
        "c.py::z",
        "a.py::y",
    ]
