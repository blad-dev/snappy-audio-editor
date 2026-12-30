"""How the runs of a commit on GitHub stand (`dev.py runs [COMMIT] [--wait MINUTES]`), in as few lines as possible.

The same error of the same test is one entry, whatever the system. What tests/known-failures.toml knows gets one
line; the rest is told with what the page and the engine were like then (tests/e2e/evidence.py). A known failure is
red all the same: this only sorts. Ends with 0 when all is green, 1 when something is red, 2 while runs are missing
or not done."""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import time
import tomllib
import zipfile
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import pipeline

KNOWN = "tests/known-failures.toml"
KEPT = "e2e-artifacts/runs"
LEFT_OUT = {"pipeline"}  # it fails only with the others, or says so itself
SEEN = 12  # lines of what was seen when it failed
PAUSE = 60.0


class GitHub(Protocol):
    def runs(self, sha: str) -> list[dict[str, Any]]: ...
    def jobs(self, run: int) -> list[dict[str, Any]]: ...
    def annotations(self, job: int) -> list[str]: ...


@dataclass
class Failure:
    test: str
    error: str
    then: list[str] = field(default_factory=list)

    @property
    def cause(self) -> tuple[str, str]:
        error = re.sub(r"0x[0-9a-fA-F]+|\b[0-9a-f]{8,}\b", "N", self.error)
        return re.sub(r"[\[#].*$", "", self.test), re.sub(r"\d+(\.\d+)?", "N", error)


Found = tuple[Failure, str, int]  # where, and the run


def read_failures(text: str) -> list[Failure]:
    """failures.txt of tests/e2e/conftest.py."""
    found = []
    for part in re.split(r"^== ", text, flags=re.MULTILINE)[1:]:
        head, _, rest = part.partition("\n")
        why, _, then = rest.partition("\n-- then\n")
        errors = re.findall(r"^E +(.+)$", why, re.MULTILINE)
        last = why.strip().splitlines()[-1:] or ["?"]
        found.append(Failure(re.sub(r" \(\w+\)$", "", head), (errors or last)[0], then.splitlines()))
    return found


def read_log(job: str, log: str, listed: Collection[str] = ()) -> list[Failure]:
    """What a failed job says beside the failures ``listed`` already: pytest's, cargo's and our own lines."""
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", re.sub(r"^\S+Z ", "", line)) for line in log.splitlines()]
    tests = {}
    for line in lines:
        if one := re.match(r"(?:FAILED|ERROR) (tests/.+?)(?:#\d+)?(?: - (.*))?$", line):
            tests.setdefault(one[1], one[2] or "?")
    if tests:
        return [Failure(test, error) for test, error in tests.items() if test not in listed]
    wanted = r"^E  |^FAILED|^ERROR|\bBAD\b|^error(\[|:)|^test .* FAILED$|: error: |panicked at|Fatal Python error"
    wanted += r"|^engine: |^page in |^  toolbar |^  no answer within "  # tests/e2e/evidence.py
    told = list(dict.fromkeys(line.strip() for line in lines if re.search(wanted, line)))
    told = told or [line for line in lines if "##[error]" in line] or ["no line tells why"]
    return [Failure(job, told[0], told[1:])]


def read_known(text: str) -> list[dict[str, str]]:
    return tomllib.loads(text).get("failure", [])


def note_for(failure: Failure, known: list[dict[str, str]]) -> str | None:
    name = failure.cause[0].rpartition("::")[2]
    for each in known:
        if each["test"] == name and re.search(each["error"], failure.error):
            return each["note"]
    return None


def told(found: list[Found], known: list[dict[str, str]], again: dict[str, str]) -> list[str]:
    causes: dict[tuple[str, str], list[Found]] = {}
    for each in found:
        causes.setdefault(each[0].cause, []).append(each)
    new, old = [], []
    for all_of_it in causes.values():
        failure = all_of_it[0][0]
        where = ", ".join(dict.fromkeys(f"{place} {run}" for _, place, run in all_of_it))
        repeated = ", ".join(dict.fromkeys(again[each.test] for each, _, _ in all_of_it if each.test in again))
        repeated = f"; repeated: {repeated}" if repeated else ""
        note = note_for(failure, known)
        if note is not None:
            old.append(
                f"known, {len(all_of_it)} times: {failure.cause[0].rpartition('::')[2]}: {note}; {where}{repeated}"
            )
            continue
        new += [f"NEW, {len(all_of_it)} times: {failure.test}", f"  {failure.error[:400]}", f"  in {where}{repeated}"]
        seen = [line for line in failure.then if not re.match(r"[+-]\d+\.\d+ s ", line)]
        new += [f"  | {line[:300]}" for line in seen[:SEEN]]
    return new + old


def _name(run: dict[str, Any]) -> str:
    return f"{pipeline.workflow_of(run)} ({run['display_title']})"


def states(github: GitHub, sha: str) -> dict[str, tuple[str, int]]:
    """Of each kind of run the newest."""
    found = {}
    for run in sorted(github.runs(sha), key=lambda each: each["id"]):
        if pipeline.workflow_of(run) not in LEFT_OUT:
            found[_name(run)] = (pipeline.state(github, run), run["id"])  # type: ignore[arg-type]
    return found


def wait(github: GitHub, sha: str, minutes: float) -> None:
    """Until all have ended, not until the first is red: what is wrong is repaired together."""
    for _ in range(max(1, round(minutes * 60 / PAUSE))):
        found = [how for how, _ in states(github, sha).values()]
        if found and not {"running", "ending", "no machine"} & set(found):
            return
        time.sleep(PAUSE)


def _bytes(path: str) -> bytes:
    return subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout


def failures_of(github: GitHub, run: int, folder: Path) -> list[Failure]:
    """Its files are kept in ``folder``, with the pictures and all that the pages said last."""
    base = f"repos/{_repository()}/actions"
    into = folder / str(run)
    if not into.exists():
        part = folder / f"{run}.part"
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
        for each in json.loads(_bytes(f"{base}/runs/{run}/artifacts?per_page=100"))["artifacts"]:
            if each["name"].startswith("e2e-artifacts-") and not each["expired"]:
                with zipfile.ZipFile(io.BytesIO(_bytes(f"{base}/artifacts/{each['id']}/zip"))) as opened:
                    opened.extractall(part / each["name"])
        part.rename(into)
    found = [
        failure
        for path in sorted(into.glob("*/failures.txt"))
        for failure in read_failures(path.read_text(encoding="utf-8", errors="replace"))
    ]
    listed = {re.sub(r"#\d+$", "", failure.test) for failure in found}
    for job in github.jobs(run):
        if job["conclusion"] in ("failure", "timed_out"):
            found += read_log(job["name"], _bytes(f"{base}/jobs/{job['id']}/logs").decode("utf-8", "replace"), listed)
    return found


def _repository() -> str:
    import release

    return release.REPOSITORY.removeprefix("https://github.com/")


def report(github: GitHub, sha: str, folder: Path) -> int:
    now = states(github, sha)
    counts = {
        how: sum(state == how for state, _ in now.values()) for how in dict.fromkeys(how for how, _ in now.values())
    }
    print(f"{sha[:8]}: " + (", ".join(f"{count} {how}" for how, count in counts.items()) or "no runs"))
    for name, (how, run) in now.items():
        if how not in ("green", "red"):
            print(f"{how}: {name} {run}")
    found: list[Found] = []
    again: dict[str, str] = {}
    for name, (how, run) in now.items():
        if how != "red":
            continue
        why = failures_of(github, run, folder) or [Failure(name, "no job tells why")]
        found += [(failure, name, run) for failure in why]
        for job in github.jobs(run):
            for text in github.annotations(job["id"]) if job["conclusion"] != "success" else ():
                if said := re.match(r"(tests/\S.*): (failed .+)$", text):
                    again[said[1]] = said[2]
    known = Path(__file__).resolve().parents[1] / KNOWN
    for line in told(found, read_known(known.read_text(encoding="utf-8")), again):
        print(line)
    if found:
        print(f"all of it, with pictures: {folder}/<run>")
    if "red" in counts:
        return 1
    return 0 if set(counts) == {"green"} else 2


def main(commit: str, minutes: float) -> int:
    root = Path(__file__).resolve().parents[1]
    sha = subprocess.run(
        ["git", "rev-parse", "--verify", f"{commit}^{{commit}}"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()
    github = pipeline.RealGitHub(_repository())
    if minutes:
        wait(github, sha, minutes)
    return report(github, sha, root / KEPT)
