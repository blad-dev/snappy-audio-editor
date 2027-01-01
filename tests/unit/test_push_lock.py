"""No push that the quick check has not found good (.githooks/pre-push, scripts/preflight.py)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import preflight  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the hook is for the computer that pushes")


@pytest.fixture
def git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A repository with the hook, and another one to push to."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    here, there = tmp_path / "here", tmp_path / "there"

    def run(*args: str, where: Path = here) -> subprocess.CompletedProcess[str]:
        who = ("-c", "user.name=a", "-c", "user.email=a@example.com")
        return subprocess.run(["git", *who, *args], cwd=where, capture_output=True, text=True, check=False)

    for folder in (here, there):
        folder.mkdir()
    run("init", "-q", "--bare", where=there)
    run("init", "-q", "-b", "main")
    shutil.copytree(ROOT / ".githooks", here / ".githooks")
    run("config", "core.hooksPath", ".githooks")
    run("remote", "add", "fork", str(there))
    (here / "a.txt").write_text("1", encoding="utf-8")
    run("add", "a.txt")
    run("commit", "-qm", "one")
    monkeypatch.setattr(preflight, "ROOT", here)
    return run


def test_what_was_not_checked_is_not_pushed(git) -> None:
    for where in ("main", "HEAD:refs/heads/next"):
        pushed = git("push", "fork", where)
        assert pushed.returncode and "preflight has not found" in pushed.stderr
    git("tag", "v1.0.0")
    assert git("push", "fork", "v1.0.0").returncode
    assert git("push", "fork", "HEAD:refs/heads/check/trial").returncode == 0


def test_what_was_checked_is_pushed_and_the_next_commit_is_locked_again(git, tmp_path) -> None:
    preflight.remember()
    assert git("push", "fork", "main").returncode == 0
    (tmp_path / "here" / "a.txt").write_text("2", encoding="utf-8")
    preflight.remember()  # not committed: what would be pushed is not what was checked
    git("commit", "-qam", "two")
    assert git("push", "fork", "main").returncode
    assert git("push", "fork", "HEAD~1:refs/heads/next").returncode == 0
    assert git("push", "fork", ":next").returncode == 0  # to delete a branch needs no check
