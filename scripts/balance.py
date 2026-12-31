"""Which job of a commit's tests ended last, and why (pipeline.py writes it into its run's summary). It judges nothing:
a part that takes much longer than its sisters is a hint to share the scenarios out anew, not a fault."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

UNEVEN = 1.4  # times what the other parts take
AT_LEAST = 3.0  # minutes more, too: a short job is soon "twice as long"
Runs = list[tuple[dict[str, Any], list[dict[str, Any]]]]


def _minutes(begin: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(begin)).total_seconds() / 60


def _name(run: dict[str, Any], job: dict[str, Any]) -> str:
    return f"{Path(run['path'].partition('@')[0]).stem} ({run['display_title']}), {job['name']}"


def _why(job: dict[str, Any]) -> str:
    """Its time: the wait for a machine, the longest step, and the rest."""
    whole = _minutes(job["started_at"], job["completed_at"])
    said = [f"waited {max(0.0, _minutes(job['created_at'], job['started_at'])):.0f}"]
    steps = [
        (_minutes(step["started_at"], step["completed_at"]), step["name"])
        for step in job.get("steps", [])
        if step.get("started_at") and step.get("completed_at")
    ]
    if steps:
        longest, name = max(steps)
        said += [f'"{name}" {longest:.0f}', f"the rest {max(0.0, whole - longest):.0f}"]
    return ", ".join(said)


def told(runs: Runs) -> list[str]:
    ran = [
        (run, job)
        for run, jobs in runs
        for job in jobs
        if job["name"] != "after" and job.get("conclusion") not in (None, "skipped") and job.get("completed_at")
    ]
    if not ran:
        return []
    last_run, last = max(ran, key=lambda each: datetime.fromisoformat(each[1]["completed_at"]))
    begin = min((run["created_at"] for run, _ in ran), key=datetime.fromisoformat)
    lines = [
        f"the tests took {_minutes(begin, last['completed_at']):.0f} minutes; last ended {_name(last_run, last)}: "
        f"{_why(last)}"
    ]
    sisters: dict[str, list[tuple[float, str]]] = {}
    for run, job in ran:
        name = _name(run, job)
        kind = re.sub(r"part \d+/\d+", "part", name)
        if kind != name:
            sisters.setdefault(kind, []).append((_minutes(job["started_at"], job["completed_at"]), name))
    for parts in sisters.values():
        took, name = max(parts)
        others = [each for each, other in parts if other != name]
        if others and took > UNEVEN * median(others) and took - median(others) > AT_LEAST:
            lines.append(f"uneven: {name} took {took:.0f} minutes, the other parts {median(others):.0f}")
    return lines
