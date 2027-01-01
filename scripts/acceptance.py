"""docs/spec/ACCEPTANCE.md, the list of all scenarios that run in real Anki, written from the tests themselves: what
each file is about (its docstring, with the features) and what each scenario checks (its docstring, or else its name)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRITTEN = ROOT / "docs" / "spec" / "ACCEPTANCE.md"
HEAD = """# Acceptance scenarios

Written by `scripts/dev.py acceptance` from `tests/e2e/`. Do not edit: `scripts/dev.py check` fails when it differs.

{all} scenarios run in real Anki, many of them in several forms. The {promised} with a ★ are promised to the owner: they
may not be removed, nor check less, without the owner's yes (`tests/e2e/promised.txt`).
"""


def _first(text: str) -> str:
    """Its first sentence."""
    text = " ".join(text.split("\n\n")[0].split())
    return re.split(r"(?<=[.!?])\s+(?=[A-Z\"`])", text, maxsplit=1)[0]


def scenarios(folder: Path) -> dict[str, tuple[str, dict[str, str]]]:
    """For each file what it is about, and its scenarios with what they check."""
    found = {}
    for path in sorted(folder.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        tests = {
            node.name: _first(ast.get_docstring(node) or "")
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        }
        about = ast.get_docstring(tree) or ""
        features = re.search(r"^Features: .*", about, re.MULTILINE)
        found[path.stem] = (f"{_first(about)} {features[0] if features else ''}".strip(), tests)
    return found


def promised(folder: Path) -> list[str]:
    lines = (folder / "promised.txt").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def written(found: dict[str, tuple[str, dict[str, str]]], kept: list[str]) -> str:
    everything = [name for _, tests in found.values() for name in tests]
    lines = [HEAD.format(all=len(everything), promised=len(kept))]
    for file, (about, tests) in found.items():
        lines += [f"## {file.removeprefix('test_').replace('_', ' ')}", "", about, ""]
        for name, what in tests.items():
            lines.append(f"- {'★ ' if name in kept else ''}`{name}`{f': {what}' if what else ''}")
        lines.append("")
    return "\n".join(lines)


def main(*, only_check: bool, root: Path = ROOT) -> list[str]:
    """Writes the list, or tells what is wrong with it."""
    folder = root / "tests" / "e2e"
    found, kept = scenarios(folder), promised(folder)
    there = {name for _, tests in found.values() for name in tests}
    if missing := sorted(set(kept) - there):
        return [f"{name} is promised to the owner (tests/e2e/promised.txt) and is gone" for name in missing]
    target = root / WRITTEN.relative_to(ROOT)
    text = written(found, kept)
    if not only_check:
        target.write_text(text, encoding="utf-8")
    elif not target.exists() or target.read_text(encoding="utf-8") != text:
        return ["docs/spec/ACCEPTANCE.md is not up to date: run scripts/dev.py acceptance"]
    return []
