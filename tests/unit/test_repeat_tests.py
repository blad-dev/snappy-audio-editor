"""Which scenarios are new, and what ten runs of one say (scripts/repeat_tests.py)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import pytest
import repeat_tests

DIFF = """diff --git a/tests/e2e/test_a.py b/tests/e2e/test_a.py
--- a/tests/e2e/test_a.py
+++ b/tests/e2e/test_a.py
@@ -3 +3,2 @@ def helper():
-old
+new
+new
@@ -20,2 +21,0 @@
-gone
-gone
"""
SOURCE = """def helper():
    pass


@mark
def test_one():
    pass


def test_two():
    pass
"""


def test_each_changed_test_is_in_one_part_and_a_change_to_all_is_cut() -> None:
    tests = [f"t{number}" for number in range(repeat_tests.MOST + 5)]
    parts = [repeat_tests.share(tests, f"{turn}/2") for turn in (1, 2)]
    assert sorted(parts[0] + parts[1]) == sorted(tests[: repeat_tests.MOST])
    assert repeat_tests.share(["a", "b", "c"], "1/1") == ["a", "b", "c"]
    assert repeat_tests.share(["a"], "2/2") == []


def test_a_test_is_found_by_its_name_alone(tmp_path, monkeypatch):
    folder = tmp_path / "tests" / "e2e"
    folder.mkdir(parents=True)
    (folder / "test_a.py").write_text(SOURCE, encoding="utf-8")
    (folder / "test_b.py").write_text("def test_one_more():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(repeat_tests, "ROOT", tmp_path)
    assert repeat_tests.named("test_one[new-a b]") == ["tests/e2e/test_a.py::test_one[new-a b]"]
    assert repeat_tests.named("tests/e2e/test_a.py::test_two") == ["tests/e2e/test_a.py::test_two"]
    assert repeat_tests.named("test_on") == []


def test_the_changed_lines_are_those_of_the_new_file():
    assert repeat_tests.changed_lines(DIFF) == {"tests/e2e/test_a.py": {3, 4, 21}}


def test_a_changed_line_belongs_to_its_test_and_so_do_its_decorators():
    assert repeat_tests.tests_at(SOURCE, {1, 2}) == []
    assert repeat_tests.tests_at(SOURCE, {5}) == ["test_one"]
    assert repeat_tests.tests_at(SOURCE, {7, 11}) == ["test_one", "test_two"]


def test_an_unknown_commit_has_no_new_tests():
    assert repeat_tests.changed_since("0" * 40) == []


def test_the_verdict_says_always_sometimes_or_not_once():
    results = [("failed", "a"), ("failed", "a#2"), ("passed", "b[x]"), ("failed", "b[x]#2"), ("passed", "c")]
    lines, well = repeat_tests.verdict(results, 2)
    assert lines == [
        "a: failed always (2 of 2)",
        "b[x]: failed sometimes (1 of 2)",
        "c: failed not once (0 of 1, stopped before 2)",
    ]
    assert not well
    assert repeat_tests.verdict([("passed", "a")], 1) == (["a: failed not once (0 of 1)"], True)


def test_a_test_that_fails_after_its_end_counts_once():
    assert repeat_tests.verdict([("passed", "a"), ("failed", "a")], 1)[0] == ["a: failed always (1 of 1)"]


def test_a_run_that_died_repeats_the_test_it_died_in(tmp_path, monkeypatch):
    monkeypatch.setattr(repeat_tests, "OUT", tmp_path)
    assert repeat_tests.failed() == []
    (tmp_path / "order.txt").write_text("tests/e2e/a::b\ntests/e2e/a::c\nQt: fatal\n", encoding="utf-8")
    assert repeat_tests.failed() == ["tests/e2e/a::c"]
    (tmp_path / "results.txt").write_text("passed\ttests/e2e/a::b\nfailed\ttests/e2e/a::x[1]\n", encoding="utf-8")
    assert repeat_tests.failed() == ["tests/e2e/a::x[1]"]


def test_what_failed_on_a_slow_computer_is_repeated_on_one():
    assert repeat_tests.slowness(["--data-safety", "--slow", "7", "-rf"]) == ["--slow", "7"]
    assert repeat_tests.slowness(["--slow=7"]) == ["--slow", "7"]
    assert repeat_tests.slowness(["--data-safety"]) == []


@pytest.mark.parametrize(
    ("ran", "late", "well"),
    [
        ("a::b a::b#2", False, True),
        ("a::b[x] a::b[x]#2 a::b[y] a::b[y]#2", False, True),
        ("a::b", False, False),  # pytest ended by itself, but too early
        ("a::b[x] a::b[x]#2 a::b[y]", False, False),
        ("", False, False),
        ("a::b", True, True),  # the time was up: what ran counts
        ("", True, False),
    ],
)
def test_repetitions_that_are_missing_are_no_success(tmp_path, monkeypatch, ran: str, late: bool, well: bool):
    monkeypatch.setattr(repeat_tests, "OUT", tmp_path)

    def run(command, **_rest):
        (tmp_path / "results.txt").write_text("".join(f"passed\t{name}\n" for name in ran.split()), encoding="utf-8")
        if late:
            raise subprocess.TimeoutExpired(command, 1)
        return type("Ended", (), {"returncode": 0})()

    monkeypatch.setattr(repeat_tests.subprocess, "run", run)
    assert repeat_tests.again(["a::b"], 2, ["python"], {}) is well


def test_the_repetition_is_told_how_slow_the_computer_is(tmp_path, monkeypatch):
    monkeypatch.setattr(repeat_tests, "OUT", tmp_path)
    asked = []

    def run(command, **_rest):
        asked.append(command)
        (tmp_path / "results.txt").write_text("passed\ttests/e2e/a::b\n", encoding="utf-8")
        return type("Ended", (), {"returncode": 0})()

    monkeypatch.setattr(repeat_tests.subprocess, "run", run)
    assert repeat_tests.again(["tests/e2e/a::b"], 1, ["python"], {}, options=["--slow", "7"])
    assert asked[0][-3:] == ["--slow", "7", "tests/e2e/a::b"]


HELPERS = """BUTTONS = ["play"]
OTHER = 1


def shown():
    return BUTTONS


@pytest.fixture
def editor():
    return shown()


def pytest_runtest_setup():
    return OTHER
"""
TESTS = """def test_far(editor):
    pass


def test_near():
    assert BUTTONS


def test_apart():
    pass
"""


def test_a_changed_helper_reaches_the_tests_that_use_it() -> None:
    """2027-01-01: a list in conftest.py was wrong, no test file had changed, and GitHub was the first to see it."""
    sources = {"conftest.py": HELPERS, "test_a.py": TESTS, "test_b.py": "def test_b():\n    pass\n"}
    assert repeat_tests.affected(sources, {"conftest.py": {1}}) == ["test_a.py::test_near", "test_a.py::test_far"]
    assert repeat_tests.affected(sources, {"conftest.py": {3}}) == []
    assert repeat_tests.affected(sources, {"test_a.py": {9, 10}}) == ["test_a.py::test_apart"]


def test_what_all_tests_use_unnamed_is_tried_once_in_each_file() -> None:
    sources = {"conftest.py": HELPERS, "test_a.py": TESTS, "test_b.py": "def test_b():\n    pass\n"}
    assert repeat_tests.affected(sources, {"conftest.py": {2}}) == ["test_a.py::test_far", "test_b.py::test_b"]


def test_a_helper_called_like_a_test_is_none() -> None:
    """2027-01-01: preflight asked pytest for browser_helpers.py::test_id, and was red for it."""
    helpers, tests = "tests/e2e/browser_helpers.py", "tests/e2e/test_a.py"
    sources = {
        helpers: "def test_id(name):\n    return name\n",
        tests: "def test_one():\n    assert test_id('a')\n",
    }
    assert repeat_tests.affected(sources, {helpers: {1}}) == [f"{tests}::test_one"]
