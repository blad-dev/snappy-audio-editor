"""What a speed run says (tests/perf/report.py)."""

from __future__ import annotations

from typing import Any

import pytest

from tests.perf import report

NOW: report.Limits = {"P3": {"edit": {"most": 15, "unit": "ms"}}, "P4": {"beyond": {"most": 25, "unit": "ms"}}}


def row(key: str, value: float, limit: float, unit: str = "ms", slack: float = 1) -> dict[str, Any]:
    return {"key": key, "what": "x", "value": value, "limit": limit, "unit": unit, "holds": value <= limit * slack}


@pytest.mark.parametrize(
    ("value", "told"),
    [(50, "50 %"), (94.6, "95 %"), (99.96, "99.9 %"), (100, "100.0 %"), (100.01, "100.1 %"), (130, "130 %")],
)
def test_a_percentage_never_changes_sides(value: float, told: str) -> None:
    assert report.percent(value, 100) == told


def test_what_is_well_takes_one_line() -> None:
    told = report.lines([row("P3.edit", 6, 15), row("P4.beyond", 15, 25), row("P5", 9, float("inf"))], 1, NOW, NOW)
    assert told == ["all 2 limits kept; the closest is P4.beyond at 60 %: x"]


def test_what_is_near_or_red_has_its_number() -> None:
    told = report.lines([row("P3.edit", 15.02, 15), row("P4.beyond", 21, 25)], 1, NOW, NOW)
    assert told[0] == "RED  100.2 % P3.edit: 15.02 of 15 ms, x"
    assert told[1] == "near    84 % P4.beyond: 21 of 25 ms, x"
    assert told[2].startswith("1 of 2 limits NOT kept")


def test_a_slow_computers_slack_is_told_and_a_file_gets_none() -> None:
    told = report.lines([row("P3.edit", 40, 15, slack=3), row("P4.beyond", 24, 25, "KB", 3)], 3, NOW, NOW)
    assert told[:2] == [
        "near    89 % P3.edit: 40 of 15 x 3 ms, x",
        "near  96.0 % P4.beyond: 24 of 25 KB, x",
    ]


def test_another_limit_than_in_the_last_release_is_told() -> None:
    before: report.Limits = {"P3": {"edit": {"most": 15}}, "P4": {"beyond": {"most": 20}}}
    told = report.lines([row("P3.edit", 6, 15), row("P4.beyond", 15, 25)], 1, NOW, before)
    assert told[0] == "ok      60 % P4.beyond: 15 of 25 ms, x; the limit is new, it was 20"
    assert len(told) == 2
    grows: report.Limits = {**NOW, "P4": {"beyond": {"most": 25, "per_second": 5.3, "unit": "ms"}}}
    told = report.lines([row("P3.edit", 6, 15), row("P4.beyond", 15, 40)], 1, NOW, grows)
    assert told[0].endswith("the limit is new, it was 25 + 5.3 per second")
