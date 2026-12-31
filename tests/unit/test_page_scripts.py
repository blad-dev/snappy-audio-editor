"""The scripts that the scenarios put into Anki's pages (tests/e2e/page_scripts.py)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_page_gets_a_script_object_of_its_own() -> None:
    """The 256th object takes the place of Anki's bridge, and the page stays empty."""
    makers = {
        path.relative_to(ROOT).as_posix()
        for folder in ("addon", "tests", "scripts")
        for path in (ROOT / folder).rglob("*.py")
        if "QWebEngineScript" + "(" in path.read_text(encoding="utf-8")
    }
    assert makers == {"tests/e2e/page_scripts.py"}
