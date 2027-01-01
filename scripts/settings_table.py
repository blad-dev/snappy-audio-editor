"""The table of all settings in docs/spec/BEHAVIOR.md, from config.json (the defaults) and the contracts (what each may
be): `dev.py settings-table` writes it, and tests/unit/test_behavior.py fails when it differs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs" / "spec" / "BEHAVIOR.md"
BEGIN, END = "<!-- written by dev.py settings-table -->\n", "<!-- until here -->"


def schemas() -> dict[str, Any]:
    folder = ROOT / "contracts"
    return {
        name: json.loads((folder / name).read_text("utf-8")) for name in ("bridge.schema.json", "common.schema.json")
    }


def allowed(rule: dict[str, Any], known: dict[str, Any], file: str = "bridge.schema.json") -> str:
    if ref := rule.get("$ref"):
        there, _, name = ref.partition("#/$defs/")
        return allowed(known[there or file]["$defs"][name], known, there or file)
    if "enum" in rule:
        return ", ".join(str(each) if each != "" else '""' for each in rule["enum"])
    if "minimum" in rule or "maximum" in rule:
        return f"{rule.get('minimum', '')} to {rule.get('maximum', '')}"
    kind = str(rule.get("type", ""))
    return "true, false" if kind == "boolean" else kind


def default(value: Any) -> str:
    if isinstance(value, list | dict) and len(json.dumps(value)) > 40:
        return f"{len(value)} entries"
    return f"`{json.dumps(value, ensure_ascii=False)}`"


def table() -> str:
    defaults = json.loads((ROOT / "addon" / "snappy_audio_editor" / "config.json").read_text("utf-8"))
    known = schemas()
    rules = known["bridge.schema.json"]["$defs"]["SettingsConfig"]["properties"]
    rows = [
        f"| `{key}` | {default(value)} | {allowed(rules.get(key, {}), known)} |\n" for key, value in defaults.items()
    ]
    return "| Key | Default | May be |\n|---|---|---|\n" + "".join(rows)


def main(only_check: bool) -> int:
    before, rest = DOCUMENT.read_text("utf-8").split(BEGIN)
    now, after = rest.split(END)
    if now == (right := table()):
        return 0
    if only_check:
        print("The settings in docs/spec/BEHAVIOR.md are not today's: run `dev.py settings-table`")
        return 1
    DOCUMENT.write_text(f"{before}{BEGIN}{right}{END}{after}", encoding="utf-8")
    return 0
