"""The list of scenarios (scripts/acceptance.py): up to date, and no promised one may go unnoticed."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
acceptance = importlib.import_module("acceptance")


def project(folder: Path, *, tests: str) -> Path:
    (folder / "tests" / "e2e").mkdir(parents=True, exist_ok=True)
    (folder / "docs" / "spec").mkdir(parents=True, exist_ok=True)
    (folder / "tests" / "e2e" / "promised.txt").write_text("# Why\ntest_kept\n", encoding="utf-8")
    (folder / "tests" / "e2e" / "test_play.py").write_text(tests, encoding="utf-8")
    return folder


def test_the_list_is_up_to_date() -> None:
    assert acceptance.main(only_check=True) == []


def test_what_it_says_and_when_it_is_too_old(tmp_path: Path) -> None:
    code = (
        '"""Play. More.\n\nFeatures: F-PLY."""\ndef test_kept():\n    """It plays. At once."""\ndef test_other(): ...\n'
    )
    root = project(tmp_path, tests=code)
    assert acceptance.main(only_check=True, root=root) != []
    assert acceptance.main(only_check=False, root=root) == []
    assert acceptance.main(only_check=True, root=root) == []
    text = (root / "docs" / "spec" / "ACCEPTANCE.md").read_text(encoding="utf-8")
    assert "## play\n\nPlay. Features: F-PLY.\n\n- ★ `test_kept`: It plays.\n- `test_other`\n" in text
    project(tmp_path, tests=code + "def test_new(): ...\n")
    assert acceptance.main(only_check=True, root=root) != []


def test_a_promised_scenario_cannot_go(tmp_path: Path) -> None:
    root = project(tmp_path, tests='"""Play."""\ndef test_other(): ...\n')
    for only_check in (True, False):
        (told,) = acceptance.main(only_check=only_check, root=root)
        assert told.startswith("test_kept is promised")
