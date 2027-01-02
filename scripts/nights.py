"""What the nights have found: every scenario that failed in the tests of the last days, how often, where, and with
which seeds, so that it can be done again (.github/workflows/away.yml).

It reads what GitHub knows: the runs, and the logs of their red jobs."""

from __future__ import annotations

import argparse
import re
import subprocess
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pipeline

FAILED = re.compile(r"^FAILED (?P<test>tests/\S+?::.+?)(?:#\d+)?(?: - (?P<why>.*))?$", re.MULTILINE)
SLOW = re.compile(r"slow computer: --slow (\d+)")
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ", re.MULTILINE)  # GitHub puts the time before each line
NO_TEST = "(no test: the job itself)"
LONGEST = 160


@dataclass
class Found:
    times: int = 0
    where: Counter[str] = field(default_factory=Counter)
    why: Counter[str] = field(default_factory=Counter)
    slow: set[str] = field(default_factory=set)
    last: str = ""  # the page of the newest job with it


def read(log: str) -> tuple[list[tuple[str, str]], set[str]]:
    """The failures of a job's log, each with its reason, and the seeds of its slow computers."""
    log = STAMP.sub("", log)
    return [(each["test"], each["why"] or "") for each in FAILED.finditer(log)], set(SLOW.findall(log))


def add(found: dict[str, Found], log: str, where: str, page: str) -> None:
    failures, slow = read(log)
    for test, why in failures or [(NO_TEST, "")]:
        one = found.setdefault(test, Found())
        one.times += 1
        one.where[where] += 1
        one.why[why[:LONGEST]] += 1
        one.slow |= slow
        one.last = one.last or page  # the newest run comes first


def told(found: dict[str, Found], runs: Counter[str], since: str) -> str:
    lines = [
        f"# The tests since {since}",
        "",
        ", ".join(f"{count} {how}" for how, count in runs.most_common()) or "none",
        "",
    ]
    if not found:
        return "\n".join([*lines, "No scenario has failed."])
    lines += ["| Scenario | Failed | Where | Why, mostly | Slow computers | Newest |", "|---|---|---|---|---|---|"]
    for test, one in sorted(found.items(), key=lambda each: -each[1].times):
        cells = [
            test.removeprefix("tests/"),
            str(one.times),
            ", ".join(f"{where} ({count})" for where, count in one.where.most_common()),
            one.why.most_common(1)[0][0],
            ", ".join(sorted(one.slow)[:5]),
            f"[job]({one.last})",
        ]
        lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
    return "\n".join(lines)


def runs_since(ask: Any, since: datetime) -> Iterator[dict[str, Any]]:
    """GitHub gives no more than 1,000 runs for one question: so a day at a time, the newest first."""
    day = datetime.now(UTC).date()
    while day >= since.date():
        for page in range(1, 11):
            some = ask(f"actions/runs?created={day}&status=completed&per_page=100&page={page}")["workflow_runs"]
            yield from some
            if len(some) < 100:
                break
        day -= timedelta(days=1)


def log_of(repository: str, job: int) -> str:
    for wait in (5, 20, None):
        got = subprocess.run(
            ["gh", "api", f"repos/{repository}/actions/jobs/{job}/logs"], capture_output=True, check=False
        )
        if got.returncode == 0:
            return got.stdout.decode("utf-8", "replace")
        if wait is None or b"HTTP 404" in got.stderr or b"HTTP 410" in got.stderr:
            return ""  # GitHub has thrown it away
        time.sleep(wait)
    return ""


def gather(
    github: Any, repository: str, runs: Iterable[dict[str, Any]], log: Any = log_of
) -> tuple[dict[str, Found], Counter[str]]:
    found: dict[str, Found] = {}
    ends: Counter[str] = Counter()
    for run in runs:
        ends[run["conclusion"]] += 1
        if run["conclusion"] not in ("failure", "timed_out"):
            continue
        for job in github.jobs(run["id"]):
            if job["conclusion"] in ("failure", "timed_out"):
                title = run["display_title"].partition(" times: ")[0]
                where = f"{run['head_branch']}: {pipeline.workflow_of(run)}, {title}"
                add(found, log(repository, job["id"]), where, job["html_url"])
    return found, ends


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    github = pipeline.RealGitHub(args.repository)
    since = datetime.now(UTC) - timedelta(days=args.days)
    found, ends = gather(github, args.repository, runs_since(github.ask, since))
    print(told(found, ends, f"{since:%Y-%m-%d}"))


if __name__ == "__main__":
    main()
