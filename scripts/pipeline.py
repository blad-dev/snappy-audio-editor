"""What GitHub does next for a commit: .github/workflows/pipeline.yml asks after each finished run.

Each system tests in a run of its own, and each Mac job too: GitHub restarts jobs only once their whole run has ended.
- A run that failed only because GitHub had no machine for it is started again. A real failure never is.
- The full set (every Anki version on every system) starts once the commit's own tests are green, and only what of it
  has not run yet. A tag v* asks for it, and nightly.yml: at night it runs also when one of them is red, so that the
  morning knows all that is wrong.
- What starts after a push's own runs keeps its green from an older commit if only tests have changed since: it is the
  same add-on then (the owner, 2027-01-02). The push's own runs never do, so each changed test runs again.
- All green and a tag: release.yml publishes the files that these runs have built and tested.

It keeps no state: it reads what GitHub knows, so a call too many does no harm."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import balance

NO_MACHINE = "was not acquired by Runner"
TRIES = 12
FULL_SET, NIGHT = "full set", "full set at night"  # as pipeline.yml names the runs that ask for it
AFTER = "after"  # the job of each run that calls pipeline.yml, and so is not done yet when it does


@dataclass(frozen=True)
class Part:
    workflow: str
    anki: str
    piece: str = ""  # of the scenarios, as "1/3"
    what: str = ""  # "new": only what is new or changed, ten times; "2022": on an older Windows

    @property
    def title(self) -> str:
        """What the workflow's run-name makes of it."""
        return (
            f"Anki {self.anki}"
            + (f", part {self.piece}" if self.piece else "")
            + (f", {self.what}" if self.what else "")
        )

    @property
    def inputs(self) -> dict[str, str]:
        if self.workflow in ("linux", "systems"):
            return {}  # all of them, always
        return (
            {"anki": self.anki}
            | ({"part": self.piece} if self.piece else {})
            | ({"what": self.what} if self.what else {})
        )

    def __str__(self) -> str:
        return f"{self.workflow} ({self.title})"


# Intel Macs are the slowest, and GitHub gives us five Macs at a time. Apple's are scarce: only in the full set.
INTEL = (*(Part("mac-intel", "stable", f"{turn}/4") for turn in (1, 2, 3, 4)), Part("mac-intel", "stable", what="new"))
PUSH = (Part("linux", "all"), Part("windows", "stable"), *INTEL)
FULL = (
    *PUSH,
    *(Part(system, anki) for system in ("windows", "mac-intel") for anki in ("25.9", "beta")),
    *(Part("mac-apple", anki) for anki in ("stable", "25.9", "beta")),
    Part("windows", "stable", what="2022"),
    Part("systems", "all"),  # the engine in other Linux distributions and on an old processor
)
EXPERIMENTAL = PUSH[:2]  # Linux and Windows: every scenario, so also those that guard notes, cards and sound files
ENGINES = (PUSH[0], PUSH[1], INTEL[0], Part("mac-apple", "stable"))
TEST = re.compile(
    r"(tests/(e2e|unit)/(.+/)?test_\w+\.py|ui/test/.+\.test\.ts)"
)  # a helper of many is none: all runs then
MOST_FILES = 300  # of a comparison; GitHub leaves out the others
WORKFLOWS = {part.workflow for part in FULL}
PARTS = {(part.workflow, part.title): part for part in FULL}


class GitHub(Protocol):
    def runs(self, sha: str) -> list[dict[str, Any]]: ...
    def jobs(self, run: int) -> list[dict[str, Any]]: ...
    def annotations(self, job: int) -> list[str]: ...
    def tags(self, sha: str) -> list[str]: ...
    def tip(self, branch: str) -> str: ...
    def before(self, sha: str) -> list[str]: ...
    def changed(self, old: str, sha: str) -> list[str] | None: ...
    def released(self, tag: str) -> bool: ...
    def restart(self, run: int) -> None: ...
    def start(self, workflow: str, ref: str, **inputs: str) -> None: ...


class RealGitHub:
    def __init__(self, repository: str) -> None:
        self.base = f"repos/{repository}"

    def ask(self, path: str, *options: str) -> Any:
        """GitHub fails to answer now and then; asking again does no harm."""
        for wait in (5, 15, 30, None):
            found = subprocess.run(
                ["gh", "api", f"{self.base}/{path}", *options], capture_output=True, text=True, check=False
            )
            if found.returncode == 0:
                return json.loads(found.stdout) if found.stdout.strip() else None
            if "HTTP 404" in found.stderr:
                return None
            if wait is None:
                raise SystemExit(f"{path}: {found.stderr}")
            time.sleep(wait)

    def runs(self, sha: str) -> list[dict[str, Any]]:
        return self.ask(f"actions/runs?head_sha={sha}&per_page=100")["workflow_runs"]

    def jobs(self, run: int) -> list[dict[str, Any]]:
        return self.ask(f"actions/runs/{run}/jobs?filter=latest&per_page=100")["jobs"]

    def annotations(self, job: int) -> list[str]:
        return [each["message"] or "" for each in self.ask(f"check-runs/{job}/annotations") or []]

    def tags(self, sha: str) -> list[str]:
        found = []
        for ref in self.ask("git/matching-refs/tags/v"):
            target = ref["object"]
            if target["type"] == "tag":
                target = self.ask(f"git/tags/{target['sha']}")["object"]
            if target["sha"] == sha:
                found.append(ref["ref"].removeprefix("refs/tags/"))
        return found

    def tip(self, branch: str) -> str:
        return self.ask(f"git/ref/heads/{branch}")["object"]["sha"]

    def before(self, sha: str) -> list[str]:
        """The last commits before this one, the newest first."""
        return [each["sha"] for each in self.ask(f"commits?sha={sha}&per_page=10") if each["sha"] != sha]

    def changed(self, old: str, sha: str) -> list[str] | None:
        """The files that differ, a renamed one with both names; None: not known for certain."""
        found = self.ask(f"compare/{old}...{sha}")
        if not found or found["status"] != "ahead" or len(found["files"]) >= MOST_FILES:
            return None
        return [name for each in found["files"] for name in (each["filename"], each.get("previous_filename")) if name]

    def released(self, tag: str) -> bool:
        return self.ask(f"releases/tags/{tag}") is not None

    # These change something: asked once, for GitHub may have done it all the same.
    def restart(self, run: int) -> None:
        subprocess.run(["gh", "api", "-X", "POST", f"{self.base}/actions/runs/{run}/rerun-failed-jobs"], check=True)

    def start(self, workflow: str, ref: str, **inputs: str) -> None:
        given = [part for name, value in inputs.items() for part in ("-f", f"inputs[{name}]={value}")]
        path = f"{self.base}/actions/workflows/{workflow}.yml/dispatches"
        subprocess.run(["gh", "api", "-X", "POST", path, "-f", f"ref={ref}", *given], check=True)


def workflow_of(run: dict[str, Any]) -> str:
    return Path(run["path"].partition("@")[0]).stem


def state(github: GitHub, run: dict[str, Any]) -> str:
    """green, red, running, ending (only the job that called us is left), cancelled, or no machine."""
    if run["status"] != "completed":
        left = [job for job in github.jobs(run["id"]) if job["status"] != "completed"]
        return "ending" if left and all(job["name"] == AFTER for job in left) else "running"
    if run["conclusion"] == "success":
        return "green"
    bad = [job for job in github.jobs(run["id"]) if job["conclusion"] not in ("success", "skipped", "neutral")]
    if bad and all(any(NO_MACHINE in text for text in github.annotations(job["id"])) for job in bad):
        return "no machine"
    return "cancelled" if run["conclusion"] == "cancelled" else "red"


def look(github: GitHub, sha: str) -> tuple[list[tuple[dict[str, Any], str]], list[dict[str, Any]]]:
    """The test runs of the commit with their states, once none is just ending; and all its runs."""
    for turn in range(60):
        time.sleep(3 if turn else 0)
        everything = github.runs(sha)
        # A pull request's run has tested its merge with main, not this commit.
        own = [run for run in everything if workflow_of(run) in WORKFLOWS and run["event"] != "pull_request"]
        tests = [(run, state(github, run)) for run in own]
        if not any(found == "ending" for _, found in tests):
            return tests, everything
    raise SystemExit("a run does not come to its end")


def states(tests: list[tuple[dict[str, Any], str]]) -> dict[Part, str]:
    """Of each part the newest run. One that was cancelled has told nothing."""
    found = dict.fromkeys(FULL, "missing")
    for run, how in sorted(tests, key=lambda each: each[0]["id"]):
        part = PARTS.get((workflow_of(run), run["display_title"]))
        if part and how != "cancelled":
            found[part] = how
    return found


def kept(github: GitHub, sha: str, found: dict[Part, str]) -> dict[Part, tuple[str, int]]:
    """What has not run for this commit, but was green for an older one with the same add-on: its commit and run."""
    open_ = {part for part in FULL if found[part] == "missing"} - set(PUSH)
    have: dict[Part, tuple[str, int]] = {}
    for old in github.before(sha) if open_ else []:
        files = github.changed(old, sha)
        if files is None or not all(TEST.fullmatch(name) for name in files):
            break  # and so for all before it
        tests, _ = look(github, old)
        then = states(tests)
        for part in [part for part in open_ if then[part] != "missing"]:
            open_.remove(part)  # the newest word counts, also a red one
            if then[part] == "green":
                have[part] = (old, _newest(tests, (part,))[0])
        if not open_:
            break
    return have


def missing(found: dict[Part, str], night: bool = False) -> list[Part]:
    """What to start for the full set: first what each push runs, and the rest only once that is green; at night, once
    it has ended."""
    first = [part for part in PUSH if found[part] == "missing"]
    enough = ("green", "red") if night else ("green",)
    if first or any(found[part] not in enough for part in PUSH):
        return first
    return [part for part in FULL if found[part] == "missing"]


def next_steps(github: GitHub, sha: str) -> tuple[list[str], bool]:
    """Does them; what it did, and whether all is well."""
    said: list[str] = []
    well = True
    tests, everything = look(github, sha)
    for run, how in tests:
        if how != "no machine":
            continue
        name = f"{workflow_of(run)} ({run['display_title']})"
        if run["run_attempt"] < TRIES:
            github.restart(run["id"])
            said.append(f"{name}: GitHub had no machine, started again (try {run['run_attempt'] + 1})")
        else:
            well = False
            said.append(f"{name}: GitHub had no machine {TRIES} times")

    found = states(tests)
    tags = github.tags(sha)
    asked = {run["display_title"] for run in everything if workflow_of(run) == "pipeline"} & {FULL_SET, NIGHT}
    older = kept(github, sha, found) if tags or asked else {}
    found |= dict.fromkeys(older, "green")
    start = missing(found, NIGHT in asked)
    if tags or asked:
        said += [
            f"{part}: {how}" + (f", from {older[part][0][:8]}: only tests have changed since" if part in older else "")
            for part, how in found.items()
        ]
    else:
        start = [part for part in INTEL if found[part] == "missing"]  # the others start by themselves at a push
    if not start and not any(how in ("running", "no machine") for _, how in tests):
        said += balance.told([(run, github.jobs(run["id"])) for run, how in tests if how != "cancelled"])
    if start:
        if not tags and github.tip("main") != sha:
            return [*said, "main has gone on: nothing more for this commit"], well
        for part in start:
            github.start(part.workflow, tags[0] if tags else "main", **part.inputs)
            said.append(f"{part}: started")
        _until_listed(github, sha, start)
    elif tags and all(how == "green" for how in found.values()):
        if github.released(tags[0]):
            said.append(f"{tags[0]} is published")
        elif any(workflow_of(run) == "release" and run["head_branch"] == tags[0] for run in everything):
            said.append("the release has been started already")
        else:
            github.start("release", tags[0])
            said.append(f"all green: {tags[0]} is being published")
    return said, well


def _until_listed(github: GitHub, sha: str, started: list[Part]) -> None:
    """GitHub lists a run some seconds after it was asked for; the next call would start it again."""
    for _ in range(20):
        titles = {(workflow_of(run), run["display_title"]) for run in github.runs(sha)}
        if all((part.workflow, part.title) in titles for part in started):
            return
        time.sleep(3)


def packs(github: GitHub, sha: str) -> list[int]:
    """The runs whose engines were tested, one for each system; an error if the full set is not green."""
    tests, _ = look(github, sha)
    found = states(tests)
    older = kept(github, sha, found)
    if bad := {part: how for part, how in found.items() if how != "green" and part not in older}:
        raise SystemExit("not green: " + ", ".join(f"{part}: {how}" for part, how in bad.items()))
    return [older[part][1] if part in older else _newest(tests, (part,))[0] for part in ENGINES]


def _newest(tests: list[tuple[dict[str, Any], str]], parts: tuple[Part, ...]) -> list[int]:
    green = sorted((run for run, how in tests if how == "green"), key=lambda run: run["id"])
    newest = {PARTS.get((workflow_of(run), run["display_title"])): run["id"] for run in green}
    return [newest[part] for part in parts]


def tested(github: GitHub, sha: str) -> list[int]:
    """The runs of Linux and Windows if both are green for exactly this commit: an experimental release takes their word
    and their engines (experimental.yml). Otherwise nothing, and it tests by itself."""
    tests, _ = look(github, sha)
    found = states(tests)
    return _newest(tests, EXPERIMENTAL) if all(found[part] == "green" for part in EXPERIMENTAL) else []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["next", "packs", "tested"])
    parser.add_argument("sha")
    args = parser.parse_args()
    github = RealGitHub(os.environ["GITHUB_REPOSITORY"])
    if args.what == "packs":
        print(*packs(github, args.sha))
        return
    if args.what == "tested":  # for $GITHUB_OUTPUT
        runs = tested(github, args.sha)
        print(f"tested={'true' if runs else 'false'}", f"runs={' '.join(map(str, runs))}", sep="\n")
        return
    said, well = next_steps(github, args.sha)
    text = "\n".join(f"- {line}" for line in said) or "- nothing to do"
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write(text + "\n")
    if not well:
        raise SystemExit("::error::see above")


if __name__ == "__main__":
    main()
