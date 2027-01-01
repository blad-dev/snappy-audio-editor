"""The rules about who may use whom (docs/architecture.toml), each seen failing on a small add-on of its own."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
architecture = importlib.import_module("architecture")

CODE = {"low": "", "middle": "from .low import a\n", "high": "import sqlite3\ndef f():\n    from . import middle\n"}


def rules(**more: object) -> dict:
    layers = {"first": {"modules": ["low"]}, "second": {"modules": ["middle"]}, "third": {"modules": ["high"]}}
    return {"layers": layers, "started_as": architecture.fingerprint(CODE), "only": {"sqlite3": ["high"]}, **more}


def faults(folder: Path, code: dict[str, str], chosen: dict) -> list[str]:
    for name, text in code.items():
        (folder / f"{name}.py").write_text(f'"""What {name} is for."""\n{text}', encoding="utf-8")
    return list(architecture.faults(architecture.python_modules(folder), chosen))


def test_the_code_keeps_the_rules_and_the_document_is_up_to_date() -> None:
    assert architecture.main(only_check=True) == []


def test_code_that_keeps_the_rules(tmp_path: Path) -> None:
    assert faults(tmp_path, CODE, rules()) == []


@pytest.mark.parametrize(
    ("change", "told"),
    [
        (
            {"middle": "def f():\n    from .high import b\n", "high": "import sqlite3\n"},
            ["middle (second) may not use high (third), a layer above it"],
        ),
        ({"low": "import sqlite3.dbapi2\n"}, ["low may not use sqlite3; only high"]),
        ({"high": ""}, ["only.sqlite3: high does not use it any more; take it off the list"]),
    ],
)
def test_a_use_that_is_not_allowed(tmp_path: Path, change: dict[str, str], told: list[str]) -> None:
    assert faults(tmp_path, CODE | change, rules()) == told


def test_a_circle_within_a_layer(tmp_path: Path) -> None:
    chosen = rules(layers={"all": {"modules": ["low", "middle", "high"]}})
    found = faults(tmp_path, CODE | {"low": "from . import high\n"}, chosen)
    assert found == ["a circle: high, low, middle use one another"]


def test_the_debt_is_allowed_and_only_gets_shorter(tmp_path: Path) -> None:
    chosen = rules(debt={"low": ["high"]})
    assert faults(tmp_path, CODE | {"low": "from . import high\n"}, chosen) == []
    assert faults(tmp_path, CODE, chosen) == ["debt: low does not use high any more; take it off the list"]


def test_a_new_module_needs_a_layer_and_a_reason(tmp_path: Path) -> None:
    code = CODE | {"extra": ""}
    assert [fault.split(":")[0] for fault in faults(tmp_path, code, rules())] == ["extra is new"]
    chosen = rules()
    chosen["layers"]["first"]["modules"].append("extra")
    assert any("needs its reason" in fault for fault in faults(tmp_path, code, chosen))
    assert any("and a reason" in fault for fault in faults(tmp_path, code, chosen | {"changed": {"extra": "added: x"}}))
    why = {"extra": "added: it hides the format of a file"}
    assert faults(tmp_path, code, chosen | {"changed": why}) == []


def test_a_module_that_was_merged_away_needs_a_reason(tmp_path: Path) -> None:
    code = {"low": "", "high": "import sqlite3\n"}
    assert [fault.split(":")[0] for fault in faults(tmp_path, code, rules())] == ["middle is gone"]
    chosen = rules()
    chosen["layers"].pop("second")
    assert any("needs its reason" in fault for fault in faults(tmp_path, code, chosen))
    assert faults(tmp_path, code, chosen | {"changed": {"middle": "gone: its two functions are in high"}}) == []


def test_a_renamed_module_is_one_gone_and_one_added(tmp_path: Path) -> None:
    chosen = rules()
    chosen["layers"]["first"]["modules"] = ["lower"]
    code = {"lower": "", "middle": "", "high": "import sqlite3\n"}
    assert any("needs its reason" in fault for fault in faults(tmp_path, code, chosen))


def test_what_a_module_may_never_reach(tmp_path: Path) -> None:
    found = faults(tmp_path, CODE, rules(never={"high": ["low"]}))
    assert found == ["high may not use low, not even by way of another"]


def test_the_ui_counts_what_is_left_in_the_built_script(tmp_path: Path) -> None:
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "core.ts").write_text(
        '// The core. More.\nimport type { A } from "./types";\nimport {\n  b,\n} from "./icons";\nimport "./side";\n'
        'export const LOOK = ".sae-x{}";\nexport { c } from "../shared";\n',
        encoding="utf-8",
    )
    core = architecture.ui_modules(tmp_path)["editor/core"]
    assert core.uses == {"editor/icons", "editor/side", "shared"}
    assert core.purpose == "The core"
