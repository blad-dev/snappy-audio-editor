"""What `dev.py runs` says of a commit (scripts/runs.py): each cause once, the new in full, the known in a line."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import runs

ROOT = Path(__file__).resolve().parents[2]

FAILURES = """== tests/e2e/test_a.py::test_one[new-1] (call)
tests/e2e/test_a.py:12: in test_one
    wait()
E   TimeoutError: Condition not met within 10.0s for: x (last result, 10.3s old: None)
E   and more of it
-- then
engine: ready, process 12, ended with None, open jobs: none; nothing against it
page in Browser 'Browse', told Anki that it is there: False, scripts that wait for that: 3
  no answer within 2.0 s
window Browser 'Browse', picture test_a-1.png
-0.100 s page -> Python: snappy:edit
== tests/e2e/test_a.py::test_one[new-1] (teardown)
E   TimeoutError: the browser did not close
"""
KNOWN = """
[[failure]]
test = "test_two"
error = "did not close"
note = "the test's own fault"
"""
LOG = """2026-12-29T20:00:00.1234567Z   env:
2026-12-29T20:00:01.1234567Z after Slower the field has [sound:a.wav], the file is there: True: BAD
2026-12-29T20:00:02.1234567Z ##[error]Process completed with exit code 1.
"""


def test_a_failure_is_its_test_its_error_and_what_was_seen_then():
    first, second = runs.read_failures(FAILURES)
    assert first.test == "tests/e2e/test_a.py::test_one[new-1]"
    assert first.error == "TimeoutError: Condition not met within 10.0s for: x (last result, 10.3s old: None)"
    assert first.then[0].startswith("engine: ready") and len(first.then) == 5
    assert second.error == "TimeoutError: the browser did not close" and not second.then


def test_the_same_error_of_the_same_test_is_one_cause_whatever_the_numbers():
    one = runs.Failure("t.py::test_one[a]", "TimeoutError: 10.3s old at 0x7f3a, file a1b2c3d4e5f6.mp3")
    same = runs.Failure("t.py::test_one[b]#7", "TimeoutError: 9.8s old at 0x11, file 99b2c3d4e5f6.mp3")
    assert one.cause == same.cause
    assert one.cause != runs.Failure("t.py::test_two", one.error).cause
    assert one.cause != runs.Failure("t.py::test_one", "KeyError: 'x'").cause


def test_without_a_list_of_failures_the_log_tells():
    (found,) = runs.read_log("installed in a new Anki", LOG)
    assert found.test == "installed in a new Anki"
    assert found.error == "after Slower the field has [sound:a.wav], the file is there: True: BAD"
    (bare,) = runs.read_log("a job", "2026-12-29T20:00:02.1234567Z ##[error]Process completed with exit code 1.\n")
    assert "exit code 1" in bare.error


def test_what_an_installation_saw_comes_with_its_failure():
    log = LOG.replace(
        "BAD\n",
        """BAD
2026-12-29T20:00:01.1234567Z engine: missing, never started, open jobs: none; Downloading 0%
2026-12-29T20:00:01.1234567Z page in AddCards 'Add', told Anki that it is there: True
2026-12-29T20:00:01.1234567Z   toolbar ord: 0, says: Downloading 0%, locked: slower
""",
    )
    (found,) = runs.read_log("installed in a new Anki", log)
    assert found.error.endswith("BAD")
    assert [line.split()[0] for line in found.then] == ["engine:", "page", "toolbar"]


MIXED = """2026-12-29T20:00:00.1234567Z E   TimeoutError: the browser did not close
2026-12-29T20:00:01.1234567Z FAILED tests/e2e/test_a.py::test_one[new-1]#3 - TimeoutError: the browser did not close
2026-12-29T20:00:01.1234567Z FAILED tests/unit/test_c.py::test_three[a b] - KeyError: 'x'
2026-12-29T20:00:02.1234567Z ##[error]Process completed with exit code 1.
"""


def test_a_failure_that_only_the_log_has_is_not_hidden_by_those_of_the_list():
    (other,) = runs.read_log("the tests", MIXED, {"tests/e2e/test_a.py::test_one[new-1]"})
    assert (other.test, other.error) == ("tests/unit/test_c.py::test_three[a b]", "KeyError: 'x'")
    assert len(runs.read_log("the tests", MIXED)) == 2
    (died,) = runs.read_log("the tests", LOG.replace("BAD", "well") + "Fatal Python error: Aborted\n", {"another"})
    assert died.error == "Fatal Python error: Aborted"


def test_a_run_whose_files_came_only_in_part_is_asked_again(monkeypatch, tmp_path):

    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as made:
        made.writestr("failures.txt", FAILURES)
    asked: list[str] = []

    def answer(path: str) -> bytes:
        asked.append(path)
        if "artifacts?" in path:
            return json.dumps(
                {"artifacts": [{"id": i, "name": f"e2e-artifacts-{i}", "expired": False} for i in (1, 2)]}
            ).encode()
        if path.endswith("/logs"):
            return MIXED.encode()
        if path.endswith("/2/zip") and len(asked) < 4:
            raise OSError("the line is gone")
        return packed.getvalue()

    monkeypatch.setattr(runs, "_bytes", answer)
    github = FakeGitHub(("linux", "Anki all", "failure"))
    with pytest.raises(OSError, match="gone"):
        runs.failures_of(github, 1, tmp_path)
    found = runs.failures_of(github, 1, tmp_path)
    assert len(found) == 5  # two of each file, and the unit test
    before = len(asked)
    assert len(runs.failures_of(github, 1, tmp_path)) == 5
    assert not [path for path in asked[before:] if "zip" in path]


def test_an_unknown_failure_is_told_in_full_and_a_known_one_in_a_line():
    where = [("windows (Anki stable)", 5), ("mac-intel (Anki beta)", 6)]
    new = runs.read_failures(FAILURES)[0]
    known = runs.Failure("tests/e2e/test_b.py::test_two[x]", "TimeoutError: the browser did not close")
    found = [(new, *where[0]), (new, *where[1]), (known, *where[0])]
    lines = runs.told(found, runs.read_known(KNOWN), {new.test: "failed sometimes (2 of 10)"})
    text = "\n".join(lines)
    assert text.count("last result") == 1
    assert "NEW, 2 times" in text and "windows (Anki stable) 5" in text and "mac-intel (Anki beta) 6" in text
    assert "failed sometimes (2 of 10)" in text
    assert "no answer within 2.0 s" in text and "page -> Python" not in text  # what was said last is in the file
    (line,) = [line for line in lines if "test_two" in line]
    assert line.startswith("known") and "the test's own fault" in line


def test_a_known_failure_is_known_only_with_its_own_error():
    known = runs.read_known(KNOWN)
    assert runs.note_for(runs.Failure("a.py::test_two", "TimeoutError: did not close"), known)
    assert runs.note_for(runs.Failure("a.py::test_two", "KeyError: 1"), known) is None
    assert runs.note_for(runs.Failure("a.py::test_two_more", "it did not close"), known) is None


def test_the_list_in_the_repository_can_be_read():
    for each in runs.read_known((ROOT / runs.KNOWN).read_text(encoding="utf-8")):
        assert each["test"] and each["error"] and each["note"]


class FakeGitHub:
    def __init__(self, *states: tuple[str, str, str]) -> None:
        self.listed = [
            {
                "id": number,
                "path": f".github/workflows/{workflow}.yml",
                "display_title": title,
                "status": "in_progress" if how == "running" else "completed",
                "conclusion": None if how == "running" else how,
            }
            for number, (workflow, title, how) in enumerate(states, 1)
        ]

    def runs(self, sha: str) -> list[dict[str, Any]]:
        return self.listed

    def jobs(self, run: int) -> list[dict[str, Any]]:
        how = self.listed[run - 1]
        return [{"id": run * 10, "name": "job", "status": how["status"], "conclusion": how["conclusion"]}]

    def annotations(self, job: int) -> list[str]:
        return ["tests/e2e/test_a.py::test_one[new-1]: failed not once (0 of 10)"]


def test_the_newest_run_of_a_kind_counts_and_the_pipelines_own_do_not():
    github = FakeGitHub(
        ("linux", "Anki all", "failure"),
        ("linux", "Anki all", "success"),
        ("pipeline", "next step", "failure"),
        ("windows", "Anki stable", "failure"),
        ("mac-intel", "Anki stable, part 1/3", "running"),
    )
    found = runs.states(github, "a" * 40)
    assert {name: how for name, (how, _run) in found.items()} == {
        "linux (Anki all)": "green",
        "windows (Anki stable)": "red",
        "mac-intel (Anki stable, part 1/3)": "running",
    }


@pytest.mark.parametrize(
    ("states", "code"),
    [
        ((("linux", "Anki all", "success"),), 0),
        ((("linux", "Anki all", "failure"),), 1),
        ((("linux", "Anki all", "running"),), 2),
        ((), 2),
    ],
)
def test_its_exit_code_tells_a_script_enough(states, code, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(runs, "failures_of", lambda *_args: runs.read_failures(FAILURES))
    assert runs.report(FakeGitHub(*states), "a" * 40, tmp_path) == code
    said = capsys.readouterr().out
    assert ("NEW" in said) == (code == 1)
    assert len(said) < 2500


def test_a_red_run_that_says_nothing_is_named(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(runs, "failures_of", lambda *_args: [])
    assert runs.report(FakeGitHub(("weekly", "weekly", "failure")), "a" * 40, tmp_path) == 1
    assert "weekly (weekly) 1" in capsys.readouterr().out


def test_waiting_ends_with_the_last_run_or_with_its_limit(monkeypatch):
    github = FakeGitHub(("linux", "Anki all", "running"))
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        if len(slept) == 2:
            github.listed[0] |= {"status": "completed", "conclusion": "success"}

    monkeypatch.setattr(runs.time, "sleep", sleep)
    runs.wait(github, "a" * 40, minutes=60)
    assert len(slept) == 2
    github.listed[0] |= {"status": "in_progress", "conclusion": None}
    slept[:] = [0, 0]
    runs.wait(github, "a" * 40, minutes=3)
    assert len(slept) - 2 <= 3


class HalfRed(FakeGitHub):
    """One job is red, the other still runs."""

    why = "Process completed with exit code 1."

    def jobs(self, run: int) -> list[dict[str, Any]]:
        other = self.listed[run - 1]["conclusion"]
        return [
            {"id": 1, "name": "part 1", "status": "completed", "conclusion": "failure"},
            {"id": 2, "name": "part 2", "status": "completed" if other else "in_progress", "conclusion": other},
        ]

    def annotations(self, job: int) -> list[str]:
        return [self.why]


def test_waiting_ends_with_the_first_red_job_unless_all_are_wanted(monkeypatch, tmp_path, capsys):
    """2026-12-31: the owner saw a red job before `--wait` told of it."""
    slept: list[float] = []
    monkeypatch.setattr(runs.time, "sleep", slept.append)
    asked: list[bool] = []
    monkeypatch.setattr(runs, "failures_of", lambda *args: asked.append(args[3]) or runs.read_failures(FAILURES))
    github = HalfRed(("linux", "Anki all", "running"))
    runs.wait(github, "a" * 40, minutes=9)
    assert not slept
    assert runs.report(github, "a" * 40, tmp_path) == 1
    assert "1 red so far" in capsys.readouterr().out and asked == [False]
    runs.wait(github, "a" * 40, minutes=9, everything=True)
    assert len(slept) == 9


def test_a_job_without_a_machine_is_no_failure_to_stop_at(monkeypatch):
    monkeypatch.setattr(HalfRed, "why", "The job was not acquired by Runner of type hosted")
    found = runs.states(HalfRed(("mac-apple", "Anki beta", "running")), "a" * 40)
    assert found["mac-apple (Anki beta)"][0] == "running"


def test_the_files_of_a_run_that_goes_on_are_not_kept_for_later(monkeypatch, tmp_path):
    names = ["e2e-artifacts-1"]

    def answer(path: str) -> bytes:
        if "artifacts?" in path:
            found = [{"id": i, "name": name, "expired": False} for i, name in enumerate(names)]
            return json.dumps({"artifacts": found}).encode()
        if path.endswith("/logs"):
            return b""
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as made:
            made.writestr("failures.txt", FAILURES)
        return packed.getvalue()

    monkeypatch.setattr(runs, "_bytes", answer)
    monkeypatch.setattr(runs, "read_log", lambda *_args: [])
    github = HalfRed(("linux", "Anki all", "running"))
    assert len(runs.failures_of(github, 1, tmp_path, ended=False)) == 2
    names.append("e2e-artifacts-2")
    assert len(runs.failures_of(github, 1, tmp_path, ended=False)) == 4
    assert len(runs.failures_of(github, 1, tmp_path)) == 4 and (tmp_path / "1").is_dir()
