"""The comparison with the last release (scripts/differences.py): what counts as different, and what was approved."""

from __future__ import annotations

import importlib
import subprocess
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
differences = importlib.import_module("differences")
Difference = differences.Difference


def entry(version: str = "1.0.0b5", cases: str = "denoise_*", clips: str = "*") -> dict[str, Any]:
    return {"version": version, "cases": cases, "clips": clips, "why": "Less hiss"}


def test_only_what_the_owner_approved_for_this_version_passes() -> None:
    hiss, echo = Difference("denoise_rnnoise", "a.mp3", "other"), Difference("loudness", "a.mp3", "other")
    assert differences.judge([hiss, echo], [entry()], "1.0.0b4") == ([echo], [hiss], [])
    assert differences.judge([hiss], [entry("1.0.0b4")], "1.0.0b4") == ([hiss], [], [])  # that is in the last release
    assert differences.judge([hiss], [entry(clips="b*")], "1.0.0b4")[0] == [hiss]


def test_an_approval_that_nothing_needs_is_told() -> None:
    assert differences.judge([], [entry(), entry("1.0.0b4")], "1.0.0b4") == ([], [], [entry()])


def test_versions_are_in_order() -> None:
    order = ["1.0.0b4", "1.0.0b10", "1.0.0", "1.0.1b1", "v2.0.0"]
    assert sorted(reversed(order), key=differences.newer) == order


def test_answers_are_compared_without_times_and_folders() -> None:
    old, new = Path("/x/old"), Path("/x/new!")  # with backslashes on Windows

    def reply(folder: Path) -> dict[str, Any]:
        argv = str(folder)
        return {"id": 7, "ok": {"output": f"{folder}/a", "compute_ms": len(argv), "duration_ms": 9, "argv": argv}}

    assert differences.told(reply(old), old) == {"duration_ms": 9, "argv": "FOLDER"}
    assert differences.told(reply(new), new) == {"duration_ms": 9, "argv": "FOLDER"}
    failed = {"id": 1, "error": {"message": f"no sound in {old}/a"}}
    assert differences.told(failed, old) == {"error": {"message": "no sound in FOLDER/a"}}


@pytest.fixture
def decoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """In place of FFmpeg: the files here are WAV already."""

    def run(command: list[str], **_: Any) -> Any:
        return SimpleNamespace(stdout=Path(command[command.index("-i") + 1]).read_bytes())

    monkeypatch.setattr(subprocess, "run", run)


def wav(path: Path, values: list[int], *, rate: int = 1000, behind: bytes = b"") -> Path:
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 3, rate, 0, "NONE", ""))
        file.writeframes(b"".join(value.to_bytes(3, "little", signed=True) for value in values))
    path.write_bytes(path.read_bytes() + behind)
    return path


@pytest.mark.usefixtures("decoded")
def test_what_is_heard_of_a_difference(tmp_path: Path) -> None:
    loud = [4_000_000, -4_000_000] * 50
    old = wav(tmp_path / "old.wav", loud)
    assert differences.heard(old, wav(tmp_path / "same.wav", loud), old) == ""
    one_off = differences.heard(old, wav(tmp_path / "one.wav", [*loud[:-1], -4_000_001]), old)
    assert one_off.startswith("what differs is at -1")  # a single value, by a single step
    half = differences.heard(old, wav(tmp_path / "half.wav", [value // 2 for value in loud]), old)
    assert half == "what differs is at -12 dB, +0 ms, -6.0 dB loud"
    assert "+20 ms" in differences.heard(old, wav(tmp_path / "long.wav", loud + [0] * 20), old)
    assert "2000 Hz" in differences.heard(old, wav(tmp_path / "rate.wav", loud, rate=2000), old)
    assert differences.heard(old, tmp_path / "a.mp3", old) == ".wav became .mp3"


@pytest.mark.usefixtures("decoded")
def test_only_an_ogg_file_may_have_other_bytes(tmp_path: Path) -> None:
    for name, told in (("a.ogg", False), ("a.wav", True)):
        (tmp_path / "new").mkdir(exist_ok=True)
        files = wav(tmp_path / name, [1, 2]), wav(tmp_path / "new" / name, [1, 2])
        files[1].write_bytes(files[1].read_bytes()[:-1] + b"\x00")  # padding
        files[0].write_bytes(files[0].read_bytes() + b"\x01")
        files[1].write_bytes(files[1].read_bytes() + b"\x02")
        assert bool(differences.heard(*files, tmp_path)) is told


def test_what_one_version_alone_has_is_told(tmp_path: Path) -> None:
    old, new = {"a": {"gone": ("render", {})}}, {"a": {"new": ("render", {})}}
    found, compared = differences.compare(old, new, None, None, tmp_path, tmp_path)
    assert compared == 2
    assert [(each.case, each.what.partition(":")[0]) for each in found] == [("gone", "gone"), ("new", "new")]


def test_the_list_of_changes_can_be_read() -> None:
    import tomllib

    for each in tomllib.loads(differences.CHANGES.read_text(encoding="utf-8")).get("change", []):
        assert set(each) == {"version", "cases", "clips", "why", "approved"}
        assert differences.newer(each["version"])
