"""The heavy commands stay within a memory limit, and tell what they needed (scripts/limits.py)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import limits

MB = limits.MB


@pytest.fixture(autouse=True)
def _systemd(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(limits.shutil, "which", lambda name: f"/usr/bin/{name}")


def group(folder: Path, megabytes: int, killed: int = 0) -> Path:
    stat = f"anon {megabytes * MB - MB}\nfile {900 * MB}\nshmem {MB}\n"
    (folder / "memory.stat").write_text(stat)
    (folder / "memory.events").write_text(f"max 0\noom 0\noom_kill {killed}\n")
    (folder / "memory.max").write_text(f"{3000 * MB}\n")
    return folder


def test_a_heavy_command_gets_a_limit_and_a_small_share() -> None:
    told = " ".join(limits.scope("test-e2e", {}, "linux"))
    assert "MemoryMax=2000M" in told and "MemorySwapMax=0" in told and "CPUWeight=20" in told


def test_while_nobody_works_here_only_the_memory_is_limited() -> None:
    told = " ".join(limits.scope("perf", {"SNAPPY_AWAY": "1"}, "linux"))
    assert "MemoryMax=2000M" in told and "CPUWeight" not in told


def test_a_computer_with_little_memory_can_be_tried() -> None:
    assert "--property=MemoryMax=900M" in limits.scope("test-e2e", {"SNAPPY_MEMORY_MB": "900"}, "linux")


@pytest.mark.parametrize(
    ("command", "env", "system"),
    [
        ("try", {}, "linux"),
        ("test-e2e", {"CI": "true"}, "linux"),
        ("test-e2e", {limits.INSIDE: "1"}, "linux"),
        ("test-e2e", {}, "win32"),
        ("test-e2e", {}, "darwin"),
    ],
)
def test_the_rest_runs_as_it_is(command: str, env: dict[str, str], system: str) -> None:
    assert limits.scope(command, env, system) == []


def test_the_highest_memory_is_told_and_kept_without_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    records = tmp_path / "out" / "memory.txt"
    with pytest.raises(SystemExit), limits.watched("test-e2e a", group(tmp_path, 700), records):
        raise SystemExit(1)
    assert "at most 700 MB of 3000 allowed" in capsys.readouterr().out
    assert records.read_text().split("\t")[1:] == ["700", "0 s", "test-e2e a\n"]


def test_a_reached_limit_is_told_and_does_not_count_as_usual(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = tmp_path / "memory.txt"
    with limits.watched("test-e2e a", group(tmp_path, 2990, killed=2), records):
        pass
    assert "LIMIT OF 3000 MB WAS REACHED and ended 2" in capsys.readouterr().out
    assert not records.exists()


@pytest.mark.parametrize(
    ("earlier", "now", "said"),
    [([1000] * 3, 1400, True), ([1000] * 3, 1250, False), ([1000] * 2, 2000, False), ([100] * 3, 250, False)],
)
def test_far_more_than_before_is_said(earlier: list[int], now: int, said: bool) -> None:
    records = "".join(f"2026-12-31 18:00\t{each}\t9 s\ttest-e2e a\n" for each in earlier)
    records += "2026-12-31 18:00\t5000\t9 s\tcheck\n" * 5
    assert bool(limits.unusual(records, "test-e2e a", now)) is said
