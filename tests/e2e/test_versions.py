"""What docs/spec/KNOWLEDGE.md says of this Anki's Python and Qt is so (scripts/versions.py)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


def test_the_table_is_right_about_this_anki() -> None:
    import versions

    now = versions.ask(sys.executable)
    row = next((row for row in versions.table() if row[0] == now[0]), None)
    if row is None:
        pytest.skip(f"the table does not have Anki {now[0]}: a newer beta")
    assert row == now
