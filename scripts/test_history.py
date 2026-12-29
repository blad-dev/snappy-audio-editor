"""How long each scenario takes on GitHub, and how often it fails: weekly.yml adds the runs of the last days to what is
known, and shows the slow and the weak ones on the page of its run.

Each run of the scenarios leaves `history.txt` in its artifact (tests/e2e/conftest.py). What is known so far is an
artifact too, `test-history`."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

Known = dict[str, dict[str, dict[str, float]]]  # test, system, numbers
HOLDS = "history.txt"
KEPT = "test-history"
SLOWEST = 25


def system(artifact: str) -> str | None:
    found = re.match(r"e2e-artifacts-(\w+-(?:linux|win32|darwin))-", artifact)
    return found[1] if found else None


def read(archive: bytes, name: str = HOLDS) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as opened:
            return opened.read(name).decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError):
        return ""


def add(known: Known, where: str, text: str) -> None:
    """``text``: a line for each test, "passed<tab>seconds<tab>test"; a repeated one is named "test#3"."""
    for line in text.splitlines():
        how, _, rest = line.partition("\t")
        seconds, _, name = rest.partition("\t")
        test = re.sub(r"#\d+$", "", name)
        if not test or not re.fullmatch(r"\d+(\.\d+)?", seconds):
            continue
        numbers = known.setdefault(test, {}).setdefault(
            where, {"runs": 0, "failed": 0, "seconds": 0.0, "again": 0, "again_failed": 0}
        )
        if test != name:
            numbers["again"] += 1
            numbers["again_failed"] += how == "failed"
        else:
            numbers["runs"] += 1
            numbers["failed"] += how == "failed"
            numbers["seconds"] = round(numbers["seconds"] + float(seconds), 2)


def told(known: Known) -> str:
    weak, slow = [], []
    for test, places in known.items():
        runs = sum(int(each["runs"]) for each in places.values())
        failed = sum(int(each["failed"]) for each in places.values())
        if failed:
            where = ", ".join(
                f"{name} {int(n['failed'])} of {int(n['runs'])}" for name, n in places.items() if n["failed"]
            )
            weak.append((failed / runs, f"| `{test}` | {failed} of {runs} | {where} |"))
        means = {name: each["seconds"] / each["runs"] for name, each in places.items() if each["runs"]}
        if means:
            worst = max(means, key=lambda name: means[name])
            mean = sum(each["seconds"] for each in places.values()) / runs
            slow.append((mean, f"| `{test}` | {mean:.1f} | {means[worst]:.1f} ({worst}) |"))
    lines = ["## Weak scenarios", ""]
    if weak:
        lines += ["| Scenario | failed | where |", "|---|---|---|", *(line for _, line in sorted(weak, reverse=True))]
    else:
        lines.append("No scenario failed.")
    lines += ["", f"## The {SLOWEST} slowest", "", "| Scenario | seconds | slowest on |", "|---|---|---|"]
    lines += [line for _, line in sorted(slow, reverse=True)[:SLOWEST]]
    return "\n".join(lines) + "\n"


def ask(path: str) -> bytes:
    return subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout


def artifacts(repository: str, query: str = "") -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for page in range(1, 40):
        part = json.loads(ask(f"repos/{repository}/actions/artifacts?per_page=100&page={page}{query}"))["artifacts"]
        found += part
        if len(part) < 100:
            break
    return [each for each in found if not each["expired"]]


def main(repository: str, out: Path) -> None:
    before = sorted(artifacts(repository, f"&name={KEPT}"), key=lambda each: each["created_at"])
    kept: dict[str, Any] = {
        "until": (datetime.now(UTC) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tests": {},
    }
    if before:
        newest = ask(f"repos/{repository}/actions/artifacts/{before[-1]['id']}/zip")
        kept = json.loads(read(newest, f"{KEPT}.json"))
    known: Known = kept["tests"]
    week: Known = {}
    until = kept["until"]
    for each in artifacts(repository):
        where = system(each["name"])
        if where is None or each["created_at"] <= kept["until"] or each["workflow_run"]["head_branch"] != "main":
            continue
        text = read(ask(f"repos/{repository}/actions/artifacts/{each['id']}/zip"))
        add(known, where, text)
        add(week, where, text)
        until = max(until, each["created_at"])
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{KEPT}.json").write_text(json.dumps({"until": until, "tests": known}, indent=0), encoding="utf-8")
    print(f"# Since {kept['until'][:10]}\n\n{told(week)}\n# Since it is counted\n\n{told(known)}")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
