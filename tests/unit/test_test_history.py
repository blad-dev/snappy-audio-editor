"""The weekly list of slow and weak scenarios (scripts/test_history.py)."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import test_history as history


def packed(**files: str) -> bytes:
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        for name, text in files.items():
            archive.writestr(name.replace("_", ".", 1), text)
    return made.getvalue()


def test_a_repeat_is_no_run_of_its_own() -> None:
    known: history.Known = {}
    history.add(
        known, "x86_64-linux", "failed\t2.0\tt::a\npassed\t1.0\tt::a#1\npassed\t1.0\tt::a#2\npassed\t0.5\tt::b\n"
    )
    assert known["t::a"]["x86_64-linux"] == {"runs": 1, "failed": 1, "seconds": 2.0, "again": 2, "again_failed": 0}
    assert known["t::b"]["x86_64-linux"]["failed"] == 0


def test_runs_add_up_and_a_broken_line_harms_nothing() -> None:
    known: history.Known = {}
    for text in ("passed\t1.0\tt::a\n", "failed\t3.0\tt::a\nhalf a li"):
        history.add(known, "aarch64-darwin", text)
    assert known["t::a"]["aarch64-darwin"]["runs"] == 2
    assert known["t::a"]["aarch64-darwin"]["seconds"] == 4.0


def test_an_artifact_tells_its_system() -> None:
    assert history.system("e2e-artifacts-x86_64-darwin-beta-1") == "x86_64-darwin"
    assert history.system("e2e-artifacts-x86_64-win32-25.9-") == "x86_64-win32"
    assert history.system("perf-artifacts") is None


def test_one_that_holds_no_history_is_passed_over() -> None:
    assert history.read(packed(order_txt="t::a\n")) == ""
    assert history.read(b"no zip") == ""
    assert history.read(packed(history_txt="passed\t1.0\tt::a\n")) == "passed\t1.0\tt::a\n"


def test_the_list_has_the_weak_ones_first_and_then_the_slow_ones() -> None:
    known: history.Known = {}
    history.add(known, "x86_64-linux", "passed\t9.0\tt::slow\nfailed\t1.0\tt::weak\npassed\t0.1\tt::quick\n")
    history.add(known, "x86_64-win32", "passed\t11.0\tt::slow\npassed\t1.0\tt::weak\n")
    text = history.told(known)
    assert "| `t::weak` | 1 of 2 | x86_64-linux 1 of 1 |" in text
    assert "| `t::slow` | 10.0 | 11.0 (x86_64-win32) |" in text
    assert text.index("t::weak") < text.index("t::slow")


def test_a_week_without_a_failure_says_so() -> None:
    known: history.Known = {}
    history.add(known, "x86_64-linux", "passed\t1.0\tt::a\n")
    assert "No scenario failed" in history.told(known)
