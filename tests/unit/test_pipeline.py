"""What GitHub does next for a commit (scripts/pipeline.py): never a real failure again, never a release that is not
green, and nothing twice."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import pipeline
from pipeline import FULL, INTEL, PUSH, Part

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40
ON_INTEL = [*({"anki": "stable", "part": f"{turn}/4"} for turn in (1, 2, 3, 4)), {"anki": "stable", "what": "new"}]
REST = [part for part in FULL if part not in PUSH]


class FakeGitHub:
    def __init__(self, tags: tuple[str, ...] = (), tip: str = SHA) -> None:
        self.listed: list[dict[str, Any]] = []
        self.of: dict[int, list[dict[str, Any]]] = {}
        self.said: dict[int, list[str]] = {}
        self._tags, self._tip = list(tags), tip
        self.published: list[str] = []
        self.restarted: list[int] = []
        self.started: list[tuple[str, str, dict[str, str]]] = []
        self.older: dict[str, tuple[FakeGitHub, list[str] | None]] = {}  # earlier commits, and what changed since

    def add(
        self,
        workflow: str,
        title: str,
        how: str = "success",
        *,
        attempt: int = 1,
        why: str = "",
        ref: str = "main",
        event: str = "push",
    ) -> int:
        run = len(self.listed) + 1
        done = how != "running"
        self.listed.append(
            {
                "id": run,
                "path": f".github/workflows/{workflow}.yml",
                "display_title": title,
                "head_branch": ref,
                "event": event,
                "status": "completed" if done else "in_progress",
                "conclusion": how if done else None,
                "run_attempt": attempt,
            }
        )
        job = {"id": run * 10, "name": "the tests", "status": "completed" if done else "in_progress", "conclusion": how}
        self.of[run] = [job, {"id": run * 10 + 1, "name": "after", "status": "completed", "conclusion": "success"}]
        self.said[run * 10] = [why] if why else []
        return run

    def all(self, parts, how: str = "success") -> None:
        for part in parts:
            self.add(part.workflow, part.title, how)

    def before(self, sha: str) -> list[str]:
        return list(self.older)

    def changed(self, old: str, sha: str) -> list[str] | None:
        return self.older[old][1]

    def runs(self, sha: str) -> list[dict[str, Any]]:
        if sha in self.older:
            return self.older[sha][0].runs(SHA)
        assert sha == SHA
        return list(self.listed)

    def jobs(self, run: int) -> list[dict[str, Any]]:
        return next(each.of[run] for each in (self, *(old for old, _ in self.older.values())) if run in each.of)

    def annotations(self, job: int) -> list[str]:
        return self.said.get(job, [])

    def tags(self, sha: str) -> list[str]:
        return self._tags

    def tip(self, branch: str) -> str:
        return self._tip

    def released(self, tag: str) -> bool:
        return tag in self.published

    def restart(self, run: int) -> None:
        self.restarted.append(run)

    def start(self, workflow: str, ref: str, **inputs: str) -> None:
        self.started.append((workflow, ref, inputs))
        part = f", part {inputs['part']}" if "part" in inputs else ""
        what = f", {inputs['what']}" if "what" in inputs else ""
        title = f"Anki {inputs.get('anki', 'all')}{part}{what}" if workflow != "release" else "release"
        self.add(workflow, title, "running", ref=ref)


NO_MAC = "The job was not acquired by Runner of type hosted even after multiple attempts"


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch) -> None:
    monkeypatch.setattr(pipeline.time, "sleep", lambda _seconds: None)


@pytest.mark.parametrize("how", ["failure", "cancelled"])
def test_a_run_without_a_machine_is_started_again(how: str) -> None:
    github = FakeGitHub()
    github.all(PUSH)
    run = github.add("mac-apple", "Anki stable", how, why=NO_MAC)
    pipeline.next_steps(github, SHA)
    assert github.restarted == [run]
    assert not github.started  # a push asks for no more than its own runs


def test_a_push_starts_the_intel_macs_each_in_a_run_of_its_own() -> None:
    github = FakeGitHub()
    github.all(PUSH[:2], "running")
    for _ in range(2):
        pipeline.next_steps(github, SHA)
    assert github.started == [("mac-intel", "main", given) for given in ON_INTEL]


def test_the_last_of_the_runs_tells_which_job_ended_last() -> None:
    github = FakeGitHub()
    github.all(PUSH[:-1])
    slow = github.add(PUSH[-1].workflow, PUSH[-1].title, "running")
    assert pipeline.next_steps(github, SHA) == ([], True)
    for number, run in enumerate(github.listed):
        run |= {"created_at": "2027-01-02T10:00:00Z", "status": "completed", "conclusion": "success"}
        times = {"created_at": "2027-01-02T10:00:00Z", "started_at": "2027-01-02T10:01:00Z"}
        github.of[run["id"]][0] |= times | {"completed_at": f"2027-01-02T10:1{number}:00Z", "conclusion": "success"}
    assert slow == len(PUSH)
    [line], _ = pipeline.next_steps(github, SHA)
    assert line.startswith("the tests took 16 minutes; last ended mac-intel (Anki stable, new)")


def test_a_push_that_a_newer_one_has_overtaken_starts_nothing() -> None:
    github = FakeGitHub(tip="b" * 40)
    github.all(INTEL, "cancelled")
    pipeline.next_steps(github, SHA)
    assert not github.started


def test_a_run_of_random_users_without_a_machine_is_started_again_too() -> None:
    github = FakeGitHub()
    run = github.add("mac-apple", "Anki beta, random", "failure", why=NO_MAC)
    pipeline.next_steps(github, SHA)
    assert github.restarted == [run]


@pytest.mark.parametrize("how", ["failure", "cancelled"])
def test_a_real_failure_is_never_started_again(how: str) -> None:
    github = FakeGitHub(tags=("v1",))
    github.all(PUSH[1:])
    github.add("linux", "Anki all", how, why="Process completed with exit code 1.")
    pipeline.next_steps(github, SHA)
    assert not github.restarted
    assert [each[0] for each in github.started] == ([] if how == "failure" else ["linux"])


def test_nor_one_beside_a_job_without_a_machine() -> None:
    github = FakeGitHub()
    run = github.add("mac-apple", "Anki stable", "failure", why=NO_MAC)
    github.of[run].append({"id": 99, "name": "other tests", "status": "completed", "conclusion": "failure"})
    pipeline.next_steps(github, SHA)
    assert not github.restarted


def test_it_gives_up_at_some_time_and_says_so() -> None:
    github = FakeGitHub()
    github.add("mac-apple", "Anki stable", "failure", why=NO_MAC, attempt=pipeline.TRIES)
    said, well = pipeline.next_steps(github, SHA)
    assert not github.restarted
    assert not well
    assert "no machine" in said[0]


def test_it_waits_for_a_run_that_is_only_calling_it() -> None:
    github = FakeGitHub()
    run = github.add("mac-apple", "Anki stable", "running")
    github.of[run] = [
        {"id": 10, "name": "the tests", "status": "completed", "conclusion": "failure"},
        {"id": 11, "name": "after", "status": "in_progress", "conclusion": None},
    ]
    github.said[10] = [NO_MAC]
    looked = 0
    runs = github.runs

    def ends_after_a_moment(sha: str) -> list[dict[str, Any]]:
        nonlocal looked
        looked += 1
        if looked == 3:
            github.listed[0] |= {"status": "completed", "conclusion": "failure"}
            github.of[run][1] |= {"status": "completed", "conclusion": "success"}
        return runs(sha)

    github.runs = ends_after_a_moment  # type: ignore[method-assign]
    pipeline.next_steps(github, SHA)
    assert github.restarted == [run]


def test_the_full_set_waits_for_the_push_and_runs_only_what_is_missing() -> None:
    github = FakeGitHub(tags=("v1",))
    github.all(PUSH[:-1])
    slow = github.add("mac-intel", "Anki stable, new", "running")
    pipeline.next_steps(github, SHA)
    assert not github.started
    github.listed[slow - 1] |= {"status": "completed", "conclusion": "success"}
    github.add("windows", "Anki beta")
    pipeline.next_steps(github, SHA)
    wanted = [(part.workflow, "v1", part.inputs) for part in REST if part != Part("windows", "beta")]
    assert ("mac-apple", "v1", {"anki": "stable"}) in wanted
    assert github.started == wanted
    pipeline.next_steps(github, SHA)
    assert github.started == wanted  # nothing twice


def test_a_tag_on_an_untested_commit_starts_with_what_a_push_runs() -> None:
    github = FakeGitHub(tags=("v1",))
    pipeline.next_steps(github, SHA)
    assert github.started == [
        ("linux", "v1", {}),
        ("windows", "v1", {"anki": "stable"}),
        *(("mac-intel", "v1", given) for given in ON_INTEL),
    ]


def test_the_night_asks_for_the_full_set_of_the_newest_commit_only() -> None:
    for tip, count in ((SHA, len(REST)), ("b" * 40, 0)):
        github = FakeGitHub(tip=tip)
        github.all(PUSH)
        github.add("pipeline", "full set")
        pipeline.next_steps(github, SHA)
        assert len(github.started) == count
        assert {each[1] for each in github.started} <= {"main"}


@pytest.mark.parametrize("tags", [(), ("v1",)])
def test_at_night_a_red_part_does_not_keep_the_others_from_running(tags: tuple[str, ...]) -> None:
    """The night of 2026-12-30: one Intel Mac was red, and seven parts told nothing at all."""
    github = FakeGitHub(tags=tags)
    github.all(PUSH[:-1])
    slow = github.add("mac-intel", "Anki stable, new", "running")
    github.add("pipeline", pipeline.NIGHT)
    pipeline.next_steps(github, SHA)
    assert not github.started  # what a push runs comes first, as always
    github.listed[slow - 1] |= {"status": "completed", "conclusion": "failure"}
    github.of[slow][0] |= {"status": "completed", "conclusion": "failure"}
    pipeline.next_steps(github, SHA)
    assert [(each[0], each[2]) for each in github.started] == [(part.workflow, part.inputs) for part in REST]
    pipeline.next_steps(github, SHA)
    assert len(github.started) == len(REST)  # nothing twice, and the red one not again
    assert "release" not in [each[0] for each in github.started]


def test_by_day_a_red_part_stops_the_full_set() -> None:
    github = FakeGitHub()
    github.all(PUSH[:-1])
    github.add("mac-intel", "Anki stable, new", "failure")
    github.add("pipeline", "full set")
    pipeline.next_steps(github, SHA)
    assert not github.started


def test_all_green_with_a_tag_is_published_once() -> None:
    github = FakeGitHub(tags=("v1",))
    github.all(FULL)
    pipeline.next_steps(github, SHA)
    pipeline.next_steps(github, SHA)
    assert github.started == [("release", "v1", {})]


def test_a_trial_release_on_main_does_not_stand_in_for_the_real_one() -> None:
    """At beta 1 the tag came after a trial of the same commit, and nothing was published."""
    github = FakeGitHub(tags=("v1",))
    github.all(FULL)
    github.add("release", "release")
    pipeline.next_steps(github, SHA)
    assert github.started == [("release", "v1", {})]


@pytest.mark.parametrize("bad", ["failure", "running", "cancelled"])
def test_nothing_is_published_while_one_part_is_not_green(bad: str) -> None:
    for part in FULL:
        github = FakeGitHub(tags=("v1",))
        github.all(each for each in FULL if each != part)
        github.add(part.workflow, part.title, bad)
        pipeline.next_steps(github, SHA)
        assert "release" not in [each[0] for each in github.started]
        with pytest.raises(SystemExit, match="not green"):
            pipeline.packs(github, SHA)


def test_a_newer_red_run_counts_more_than_an_older_green_one() -> None:
    github = FakeGitHub(tags=("v1",))
    github.all(FULL)
    github.add("linux", "Anki all", "failure")
    pipeline.next_steps(github, SHA)
    assert not github.started


def test_the_engines_come_from_the_runs_that_tested_them() -> None:
    github = FakeGitHub()
    github.all(FULL)
    github.add("mac-intel", "Anki stable, fresh")
    titles = [
        (pipeline.workflow_of(github.listed[run - 1]), github.listed[run - 1]["display_title"])
        for run in pipeline.packs(github, SHA)
    ]
    assert titles == [
        ("linux", "Anki all"),
        ("windows", "Anki stable"),
        ("mac-intel", "Anki stable, part 1/4"),
        ("mac-apple", "Anki stable"),
    ]


def test_an_experimental_release_takes_the_word_of_linux_and_windows() -> None:
    github = FakeGitHub()
    github.add("linux", "Anki all", "failure")
    windows = github.add("windows", "Anki stable")
    linux = github.add("linux", "Anki all")
    github.all(INTEL, "failure")  # the Macs are told of as not tested
    assert pipeline.tested(github, SHA) == [linux, windows]


@pytest.mark.parametrize("bad", ["failure", "running", "cancelled", "missing", "another run", "a pull request"])
def test_but_only_if_both_are_green_for_exactly_this_commit(bad: str) -> None:
    for part in PUSH[:2]:
        github = FakeGitHub()
        github.all(each for each in FULL if each != part)
        if bad == "another run":
            github.add(part.workflow, f"{part.title}, random")
        elif bad == "a pull request":
            github.add(part.workflow, part.title, event="pull_request")
        elif bad != "missing":
            github.add(part.workflow, part.title, bad)
        assert pipeline.tested(github, SHA) == []


def test_the_workflows_are_named_as_the_script_expects() -> None:
    folder = ROOT / ".github" / "workflows"
    for workflow in pipeline.WORKFLOWS:
        text = (folder / f"{workflow}.yml").read_text(encoding="utf-8")
        title = re.search(r"^run-name: (.*)$", text, re.MULTILINE)
        assert title and title[1].startswith("Anki "), workflow
        assert f"\n  {pipeline.AFTER}:\n" in text, workflow
        assert "workflow_dispatch:" in text, workflow
    asks = (folder / "pipeline.yml").read_text(encoding="utf-8")
    assert "'full set'" in asks and f"'{pipeline.NIGHT}'" in asks
    assert "-f night=true" in (folder / "nightly.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in (folder / "release.yml").read_text(encoding="utf-8")


OLD = "0" * 40
ONLY_TESTS = ["tests/e2e/test_caret_after_an_edit.py", "tests/unit/test_pipeline.py", "ui/test/core.test.ts"]


def after_an_older_one(changed: list[str] | None, older: str = "success") -> FakeGitHub:
    """A tagged commit whose push is green, and one before it for which everything has run."""
    github, old = FakeGitHub(tags=("v1",)), FakeGitHub()
    github.all(PUSH)
    old.listed = [{"id": 0}] * 100  # other numbers for its runs
    old.all(FULL, older)
    old.listed = old.listed[100:]
    github.older[OLD] = (old, changed)
    return github


def test_what_was_green_for_the_same_add_on_does_not_run_again() -> None:
    github = after_an_older_one(ONLY_TESTS)
    said, _ = pipeline.next_steps(github, SHA)
    assert [each[0] for each in github.started] == ["release"]
    assert f"{REST[0]}: green, from 00000000: only tests have changed since" in said
    assert [run > 100 for run in pipeline.packs(github, SHA)] == [False, False, False, True]


@pytest.mark.parametrize(
    "changed",
    [
        None,
        *(
            [*ONLY_TESTS, other]
            for other in (
                "addon/snappy_audio_editor/editor.py", "ui/src/editor/svelte.ts", "engine/crates/engine/src/main.rs",
                "tests/e2e/conftest.py", "tests/e2e/editor_helpers.py", "tests/e2e/data-safety.txt",
                "scripts/pipeline.py", ".github/workflows/linux.yml", "addon/test_x.py",
            )
        ),
    ],
)  # fmt: skip
def test_everything_runs_when_more_than_tests_may_have_changed(changed: list[str] | None) -> None:
    github = after_an_older_one(changed)
    with pytest.raises(SystemExit, match="not green"):
        pipeline.packs(github, SHA)
    pipeline.next_steps(github, SHA)
    assert len(github.started) == len(REST)


@pytest.mark.parametrize("how", ["failure", "running", "cancelled"])
def test_what_was_not_green_runs_again(how: str) -> None:
    github = after_an_older_one(ONLY_TESTS, how)
    pipeline.next_steps(github, SHA)
    assert len(github.started) == len(REST)


def test_an_older_green_one_does_not_hide_a_red_one_between() -> None:
    github = after_an_older_one(ONLY_TESTS)
    between = FakeGitHub()
    between.all(REST[:1], "failure")
    github.older = {"1" * 40: (between, ONLY_TESTS), **github.older}
    pipeline.next_steps(github, SHA)
    assert [each[0] for each in github.started] == [REST[0].workflow]


def test_a_push_and_its_own_red_runs_take_nothing_from_an_older_one() -> None:
    github = after_an_older_one(ONLY_TESTS)
    github.add(REST[0].workflow, REST[0].title, "failure")
    github.add(PUSH[0].workflow, PUSH[0].title, "failure")
    pipeline.next_steps(github, SHA)
    assert not github.started
    with pytest.raises(SystemExit, match=r"linux \(Anki all\): red, .*: red"):
        pipeline.packs(github, SHA)


def test_what_a_push_runs_is_never_kept_for_it_has_the_changed_tests() -> None:
    github = after_an_older_one(ONLY_TESTS)
    github.listed = [run for run in github.listed if run["display_title"] != PUSH[1].title]
    pipeline.next_steps(github, SHA)
    assert [each[0] for each in github.started] == [PUSH[1].workflow]
    with pytest.raises(SystemExit, match="not green"):
        pipeline.packs(FakeGitHub(tags=("v1",)), SHA)


def test_github_says_what_has_changed(monkeypatch) -> None:
    answers: dict[str, Any] = {}
    monkeypatch.setattr(pipeline.RealGitHub, "ask", lambda _self, path: answers.get(path))
    github = pipeline.RealGitHub("x/y")
    assert github.changed("a", "b") is None
    moved = {"filename": "tests/e2e/test_a.py", "previous_filename": "scripts/a.py"}
    for status, files, known in (
        ("ahead", [moved], ["tests/e2e/test_a.py", "scripts/a.py"]),
        ("diverged", [moved], None),
        ("ahead", [moved] * pipeline.MOST_FILES, None),
    ):
        answers["compare/a...b"] = {"status": status, "files": files}
        assert github.changed("a", "b") == known
    answers["commits?sha=b&per_page=10"] = [{"sha": "b"}, {"sha": "a"}]
    assert github.before("b") == ["a"]
