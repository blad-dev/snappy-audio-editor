"""What the nights have found, in one table (scripts/nights.py)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import nights

ROOT = Path(__file__).resolve().parents[2]

LOG = """2027-01-05T06:00:00.123Z slow computer: --slow 20831
2027-01-05T06:00:01.123Z FAILED tests/e2e/test_a.py::test_x[next note]#7 - AssertionError: a | b
2027-01-05T06:00:01.124Z FAILED tests/e2e/test_a.py::test_x[next note]#9 - AssertionError: a | b
2027-01-05T06:00:01.125Z FAILED tests/unit/test_b.py::test_y
"""


def run(number: int, conclusion: str) -> dict[str, Any]:
    return {
        "id": number,
        "conclusion": conclusion,
        "head_branch": "recognition",
        "path": ".github/workflows/one.yml",
        "display_title": "linux, Anki stable, slow",
    }


class GitHub:
    asked: list[int]

    def __init__(self) -> None:
        self.asked = []

    def jobs(self, number: int) -> list[dict[str, Any]]:
        self.asked.append(number)
        return [
            {"id": number * 10, "conclusion": "success", "html_url": "green"},
            {"id": number * 10 + 1, "conclusion": "failure", "html_url": f"page{number}"},
        ]


def test_the_rounds_of_one_scenario_are_counted_together() -> None:
    failures, slow = nights.read(LOG)
    assert [test for test, _ in failures] == ["tests/e2e/test_a.py::test_x[next note]"] * 2 + [
        "tests/unit/test_b.py::test_y"
    ]
    assert slow == {"20831"}


def test_only_red_jobs_are_read_and_each_failure_is_told_with_its_seed() -> None:
    github, logs = GitHub(), []

    def log(_repository: str, job: int) -> str:
        logs.append(job)
        return LOG

    runs = [run(3, "failure"), run(2, "success"), run(1, "timed_out"), run(0, "cancelled")]
    found, ends = nights.gather(github, "r", runs, log)
    assert (github.asked, logs) == ([3, 1], [31, 11])
    assert ends == Counter(failure=1, success=1, timed_out=1, cancelled=1)
    table = nights.told(found, ends, "2027-01-04").splitlines()
    (x,) = [line for line in table if "test_x" in line]
    assert "| 4 |" in x and "(4)" in x and "20831" in x and "[job](page3)" in x and "a \\| b" in x


def test_a_red_job_without_a_failed_test_is_not_forgotten() -> None:
    found, ends = nights.gather(GitHub(), "r", [run(1, "failure")], lambda *_: "the machine was lost")
    assert nights.NO_TEST in nights.told(found, ends, "x")
    assert "No scenario has failed" in nights.told({}, Counter(), "x")


def test_the_nights_while_away_wait_for_the_owners_switch() -> None:
    text = (ROOT / ".github" / "workflows" / "away.yml").read_text(encoding="utf-8")
    start = text.partition("\n  start:\n")[2].partition("\n  sum:\n")[0]
    assert "if: github.event_name != 'schedule' || vars.NIGHTS_AWAY == 'on'" in start
