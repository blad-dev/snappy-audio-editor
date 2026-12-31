"""Which job ended last and why (scripts/balance.py)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import balance


def at(minute: float) -> str:
    return f"2027-01-02T10:{int(minute):02}:{round(minute % 1 * 60):02}Z"


def job(name: str, asked: float, begin: float, end: float, steps: tuple[tuple[str, float], ...] = ()) -> dict[str, Any]:
    made, now = [], begin
    for step, minutes in steps:
        made.append({"name": step, "started_at": at(now), "completed_at": at(now + minutes)})
        now += minutes
    times = {"created_at": at(asked), "started_at": at(begin), "completed_at": at(end)}
    return {"name": name, "conclusion": "success", "steps": made, **times}


def run(workflow: str, title: str, created: float = 0) -> dict[str, Any]:
    return {"path": f".github/workflows/{workflow}.yml@main", "display_title": title, "created_at": at(created)}


def test_the_last_job_is_named_with_its_wait_and_its_longest_step() -> None:
    linux = (run("linux", "Anki all"), [job("Anki stable, part 1/3", 1, 1, 12), job("after", 12, 12, 40)])
    mac = (run("mac-intel", "Anki stable, part 1/4"), [job("intel", 1, 6, 30, (("Set up job", 1), ("e2e", 22)))])
    assert balance.told([linux, mac]) == [
        'the tests took 30 minutes; last ended mac-intel (Anki stable, part 1/4), intel: waited 5, "e2e" 22, the rest 2'
    ]


def test_a_part_that_takes_much_longer_than_its_sisters_is_told_of() -> None:
    parts = [job(f"Anki stable, part {turn}/3", 0, 1, end) for turn, end in ((1, 28), (2, 13), (3, 14))]
    macs = [(run("mac-intel", f"Anki stable, part {turn}/4"), [job("intel", 0, 0, 13 + turn)]) for turn in (1, 2, 3, 4)]
    lines = balance.told([(run("linux", "Anki all"), parts), *macs])
    assert lines[1:] == ["uneven: linux (Anki all), Anki stable, part 1/3 took 27 minutes, the other parts 12"]


def test_short_jobs_and_jobs_that_did_not_run_are_no_matter() -> None:
    skipped = job("the engine's own tests", 0, 0, 50) | {"conclusion": "skipped"}
    running = job("perf", 0, 0, 50) | {"conclusion": None, "completed_at": None}
    small = [job("x, part 1/2", 0, 0, 3), job("x, part 2/2", 0, 0, 1)]
    assert len(balance.told([(run("linux", "Anki all"), [skipped, running, *small])])) == 1
    assert balance.told([]) == balance.told([(run("linux", "Anki all"), [skipped])]) == []
