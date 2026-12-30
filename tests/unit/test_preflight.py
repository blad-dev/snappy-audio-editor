"""The quick check before a push (scripts/preflight.py) tells all that is wrong at once, and never passes by silence."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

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


def test_an_installation_is_good_only_if_it_says_so(monkeypatch, tmp_path) -> None:
    ended = {"returncode": 0, "stdout": "installed\nthe file is there: True: good\n"}
    asked = []

    def run(command, **rest):
        asked.append(command)
        return type("Ended", (), ended)()

    monkeypatch.setattr(preflight.subprocess, "run", run)
    install = preflight.installation(["python"], {}, tmp_path / "a.ankiaddon", tmp_path / "e.zip", 0.3)
    assert install() == ""
    assert asked[0][-4:] == ["--engine", str(tmp_path / "e.zip"), "--arrives", "0.3"]
    ended["stdout"] = "installed\n"  # it ended before the edit
    assert "installed" in install()
    ended.update(returncode=1, stdout="the file is there: False: BAD\nlocked: slower\n")
    assert "locked: slower" in install()


def test_an_installation_that_hangs_is_red(monkeypatch, tmp_path) -> None:
    def run(command, **rest):
        raise subprocess.TimeoutExpired(command, rest["timeout"], output=b"installed")

    monkeypatch.setattr(preflight.subprocess, "run", run)
    said = preflight.installation(["python"], {}, tmp_path / "a", tmp_path / "e", 0.0)()
    assert "stopped after" in said and "installed" in said


def test_the_engine_rule_is_the_one_that_a_release_uses(monkeypatch) -> None:
    seen = {}

    def run(command, **rest):
        seen.update(command=command, env=rest["env"])
        return type("Ended", (), {"returncode": 1, "stdout": "::error::the engine changed since engine-v0.2.0\n"})()

    monkeypatch.setattr(preflight.subprocess, "run", run)
    assert "the engine changed" in preflight.engine_rule()
    assert seen["command"] == ["bash", ".github/version.sh"]
    assert seen["env"]["GITHUB_REF_TYPE"] == "branch" and seen["env"]["GH_REPO"].endswith("snappy-audio-editor")
