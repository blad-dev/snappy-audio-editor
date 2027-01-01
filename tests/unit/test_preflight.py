"""The quick check before a push (scripts/preflight.py) tells all that is wrong at once, and never passes by silence."""

from __future__ import annotations

import os
import sys
import time
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import preflight


def test_all_is_told_and_one_fault_makes_it_red(capsys) -> None:
    def broken() -> str:
        raise OSError("no such file")

    parts = [("rule", lambda: ""), ("window", lambda: "locked\nDownloading 0%"), ("package", broken)]
    assert preflight.told(parts) is False
    out = capsys.readouterr().out
    assert "good  rule" in out
    assert "BAD   window" in out and "Downloading 0%" in out
    assert "BAD   package" in out and "no such file" in out
    assert preflight.told([("rule", lambda: "")]) is True


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_an_installation_is_good_only_if_it_says_so() -> None:
    env = dict(os.environ)
    assert preflight.in_anki(python("print('the file is there: True: good')"), env)() == ""
    assert "installed" in preflight.in_anki(python("print('installed')"), env)()  # it ended before the edit
    assert "said nothing" in preflight.in_anki(python(""), env)()
    assert "locked" in preflight.in_anki(python("print('x: good, then locked'); raise SystemExit(1)"), env)()


@pytest.mark.skipif(sys.platform == "win32", reason="it has no process groups")
def test_what_hangs_is_red_and_leaves_no_program_behind(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(preflight, "SECONDS", 1.5)
    child = "import time, pathlib; time.sleep(3); pathlib.Path('alive').write_text('')"
    code = f"import os, subprocess, sys, time; print('installed', flush=True); os.chdir({str(tmp_path)!r});"
    code += f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"
    said = preflight.in_anki(python(code), dict(os.environ))()
    assert "stopped after" in said and "installed" in said
    time.sleep(2.5)
    assert not (tmp_path / "alive").exists()


def test_changed_scenarios_run_on_each_anki_and_a_missing_one_is_told(tmp_path, capsys) -> None:
    """2026-12-31: a scenario that had run on the newer Ankis only was red on GitHub with 25.09."""
    test = tmp_path / "test_x.py"
    test.write_text("def test_a(): pass\n", encoding="utf-8")
    here, missing = Path(sys.executable), tmp_path / "2509" / "bin" / "python"
    ((name, run),) = preflight.scenarios([str(test)], [here, missing], dict(os.environ))
    assert "NOT tried on the Anki of 2509" in capsys.readouterr().out
    assert "1 scenarios that" in name and run() == ""
    test.write_text("def test_a(): assert 1 == 2\n", encoding="utf-8")
    assert "assert 1 == 2" in run()
    test.write_text("", encoding="utf-8")
    assert run()  # nothing ran, which is not good
    assert preflight.scenarios([], [here, missing], {}) == []


def test_the_last_published_version_is_fetched_once_and_no_trial_is_taken_for_it(monkeypatch, tmp_path) -> None:
    fetched = []

    def run(command, **_rest):
        if command[2] == "list":
            return type("Ended", (), {"stdout": "experimental-1.0.0b3.dev1\nengine-v0.2.0\nv1.0.0b2\nv1.0.0b1\n"})()
        fetched.append((command[3], command[5]))
        with zipfile.ZipFile(tmp_path / command[5], "w") as package:
            package.writestr("runtime.py", 'ENGINE_VERSION = "0.2.0"\n')
        return type("Ended", (), {"stdout": ""})()

    monkeypatch.setattr(preflight, "PUBLISHED", tmp_path)
    monkeypatch.setattr(preflight.subprocess, "run", run)
    addon, engine = preflight.published("x86_64-linux")
    assert addon.name == "snappy-audio-editor-1.0.0b2.ankiaddon"
    assert engine.name == "snappy-engine-0.2.0-x86_64-linux.zip"
    assert preflight.published("x86_64-linux") == (addon, engine)
    assert fetched == [("v1.0.0b2", addon.name), ("engine-v0.2.0", engine.name)]


def test_the_engine_rule_is_the_one_that_a_release_uses(monkeypatch) -> None:
    seen = {}

    def run(command, **rest):
        seen.update(command=command, env=rest["env"])
        return type("Ended", (), {"returncode": 1, "stdout": "::error::the engine changed since engine-v0.2.0\n"})()

    monkeypatch.setattr(preflight.subprocess, "run", run)
    assert "the engine changed" in preflight.engine_rule()
    assert seen["command"] == ["bash", ".github/version.sh"]
    assert seen["env"]["GITHUB_REF_TYPE"] == "branch" and seen["env"]["GH_REPO"].endswith("snappy-audio-editor")


def test_a_change_that_reaches_every_scenario_runs_them_all(monkeypatch, tmp_path) -> None:
    """2027-01-01: one of 597 was red, far down the list; the nearest hundred would have been green."""
    asked: list[tuple[int, str]] = []

    def scenarios(tests: list[str], pythons: list[Path], _env: dict[str, str]) -> list[preflight.Part]:
        asked.extend((len(tests), python.name) for python in pythons)
        return [("", lambda: "")]

    monkeypatch.setattr(preflight, "scenarios", scenarios)
    stable, others = Path("stable"), [Path("oldest"), Path("next")]
    preflight.reached_scenarios([f"t{number}" for number in range(301)], stable, others, {})
    assert asked == [(101, "stable"), (100, "stable"), (100, "stable"), (100, "oldest"), (100, "next")]
    asked.clear()
    preflight.reached_scenarios(["t"], stable, others, {})
    assert asked == [(1, "stable"), (1, "oldest"), (1, "next")]
