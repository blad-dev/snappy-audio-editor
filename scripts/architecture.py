"""What the code is made of and who uses whom, read from the code: checked against docs/architecture.toml, and written
to docs/ARCHITECTURE.md with the lists of modules and the diagrams (SPEC §5).

The rules say which layer a module is in. A module may use its own layer and those below it, never one above, and never
in a circle. ``debt`` names the uses that break this since before the rules; the list may only get shorter.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "docs" / "architecture.toml"
WRITTEN = ROOT / "docs" / "ARCHITECTURE.md"
ADDON = "addon/snappy_audio_editor"
Edge = tuple[str, str]


class Module(NamedTuple):
    path: str
    purpose: str
    uses: frozenset[str]  # modules of ours
    outside: frozenset[str]  # what it imports from elsewhere


# --- Reading the code ---------------------------------------------------------------------------------


def _sentence(text: str) -> str:
    text = " ".join(text.split("\n\n")[0].split())
    return re.split(r"(?<=[a-z0-9)”\"`])[.:;](?=\s|$)", text, maxsplit=1)[0].rstrip(".").replace("|", "\\|")


def python_modules(folder: Path) -> dict[str, Module]:
    """Imports inside functions count, too: they only come later."""
    names = {path.stem for path in folder.glob("*.py")}
    found = {}
    for path in sorted(folder.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        uses: set[str] = set()
        outside: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                outside |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                outside.add(node.module or "")
            elif isinstance(node, ast.ImportFrom):
                uses |= {node.module.split(".")[0]} if node.module else {alias.name for alias in node.names}
        purpose = _sentence(ast.get_docstring(tree) or "")
        found[path.stem] = Module(path.name, purpose, frozenset(uses & names - {path.stem}), frozenset(outside))
    return found


IMPORT = re.compile(r'^(?:import|export)(?P<type> type)? (?:[^;"=]*? from )?"(?P<what>[^"]+)"', re.MULTILINE)


def ui_modules(folder: Path) -> dict[str, Module]:
    """Types alone do not count: nothing of them is left in the built script."""
    found = {}
    for path in sorted(folder.rglob("*.ts")):
        text = path.read_text(encoding="utf-8")
        uses, outside = set(), set()
        for each in IMPORT.finditer(text):
            if each["type"]:
                continue
            if each["what"].startswith("."):
                uses.add((path.parent / each["what"]).resolve().relative_to(folder.resolve()).as_posix())
            else:
                outside.add(each["what"])
        name = path.relative_to(folder).with_suffix("").as_posix()
        comment = re.match(r"(?:\s*//[^\n]*\n)+|\s*/\*.*?\*/", text, re.DOTALL)
        words = re.sub(r"^\s*(?://|/\*+|\*/?)", "", comment[0], flags=re.MULTILINE) if comment else ""
        found[name] = Module(f"{name}.ts", _sentence(words), frozenset(uses), frozenset(outside))
    return found


def engine_modules(folder: Path) -> dict[str, Module]:
    """The crates, and which of ours each depends on."""
    found = {}
    for path in sorted(folder.glob("*/Cargo.toml")):
        needs = set(tomllib.loads(path.read_text(encoding="utf-8")).get("dependencies", {}))
        source = next(each for each in (path.parent / "src/lib.rs", path.parent / "src/main.rs") if each.exists())
        words = re.match(r"(?://![^\n]*\n)*", source.read_text(encoding="utf-8"))
        purpose = _sentence(re.sub(r"^//! ?", "", words[0], flags=re.MULTILINE) if words else "")
        ours = {each.removeprefix("snappy-") for each in needs if each.startswith("snappy-")}
        others = frozenset(each for each in needs if not each.startswith("snappy-"))
        found[path.parent.name] = Module(path.parent.name, purpose, frozenset(ours), others)
    return found


def read(root: Path = ROOT) -> dict[str, dict[str, Module]]:
    return {
        "python": python_modules(root / ADDON),
        "ui": ui_modules(root / "ui" / "src"),
        "engine": engine_modules(root / "engine" / "crates"),
    }


# --- Checking ------------------------------------------------------------------------------------------


def circles(edges: Iterable[Edge]) -> list[set[str]]:
    """The groups of modules that all use one another, directly or not."""
    after: dict[str, set[str]] = {}
    for user, used in edges:
        after.setdefault(user, set()).add(used)

    def reach(start: str) -> set[str]:
        seen: set[str] = set()
        to_do = [start]
        while to_do:
            new = after.get(to_do.pop(), set()) - seen
            seen |= new
            to_do += new
        return seen

    reached = {name: reach(name) for name in after}
    left = {name for name in after if name in reached[name]}
    groups = []
    while left:
        group = {other for other in reached[min(left)] if min(left) in reached.get(other, set())}
        groups.append(group)
        left -= group
    return sorted(groups, key=lambda group: (-len(group), min(group)))


def _edges(modules: dict[str, Module]) -> set[Edge]:
    return {(name, used) for name, module in modules.items() for used in module.uses}


def _debt(rules: dict[str, Any]) -> set[Edge]:
    return {(user, used) for user, all_used in rules.get("debt", {}).items() for used in all_used}


def fingerprint(names: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()[:12]


def faults(modules: dict[str, Module], rules: dict[str, Any]) -> Iterator[str]:
    """Where the code and the rules differ, each with what to do."""
    layers: dict[str, list[str]] = {name: layer["modules"] for name, layer in rules["layers"].items()}
    placed = [name for names in layers.values() for name in names]
    for name in sorted({name for name in placed if placed.count(name) > 1}):
        yield f"{name} is in more than one layer"
    for name in sorted(modules.keys() - set(placed)):
        yield f"{name} is new: put it into a layer, and say under `changed` why it is a module of its own"
    for name in sorted(set(placed) - modules.keys()):
        yield f"{name} is gone: take it out of its layer, and say under `changed` where its work went"
    for name, module in modules.items():
        if not module.purpose:
            yield f"{name} does not say at its top what it is for"

    changed: dict[str, str] = rules.get("changed", {})
    for name, why in changed.items():
        if not re.match(r"(added|gone): \S.{19,}", why):
            yield f"changed.{name} must be `added: ` or `gone: ` and a reason"
    added = {name for name, why in changed.items() if why.startswith("added")}
    gone = changed.keys() - added
    if fingerprint((set(placed) - added) | gone) != rules["started_as"]:
        yield "the modules are not those of the start and what `changed` tells: each one added or gone needs its reason"

    level = {name: index for index, names in enumerate(layers.values()) for name in names}
    layer_of = {name: layer for layer, names in layers.items() for name in names}
    edges, debt = _edges(modules), _debt(rules)
    for user, used in sorted(debt - edges):
        yield f"debt: {user} does not use {used} any more; take it off the list"
    allowed = {edge for edge in edges - debt if edge[0] in level and edge[1] in level}
    for user, used in sorted(allowed):
        if level[user] < level[used]:
            yield f"{user} ({layer_of[user]}) may not use {used} ({layer_of[used]}), a layer above it"
    for group in circles(allowed):
        yield "a circle: " + ", ".join(sorted(group)) + " use one another"

    for what, users in rules.get("only", {}).items():
        found = {name for name, module in modules.items() if any(_is_of(each, what) for each in module.outside)}
        for name in sorted(found - set(users)):
            yield f"{name} may not use {what}; only {', '.join(users)}"
        for name in sorted(set(users) - found):
            yield f"only.{what}: {name} does not use it any more; take it off the list"
    for what, unwanted in rules.get("never", {}).items():
        for name in sorted(_all_used(what, edges) & set(unwanted)):
            yield f"{what} may not use {name}, not even by way of another"


def _is_of(imported: str, what: str) -> bool:
    return imported == what or imported.startswith(f"{what}.")


def _all_used(name: str, edges: set[Edge]) -> set[str]:
    seen, to_do = set(), [name]
    while to_do:
        user = to_do.pop()
        new = {used for by, used in edges if by == user} - seen
        seen |= new
        to_do += new
    return seen


# --- Writing ------------------------------------------------------------------------------------------


def _node(name: str) -> str:
    return "n_" + re.sub(r"\W", "_", name)


def _layers_diagram(modules: dict[str, Module], rules: dict[str, Any]) -> list[str]:
    """Each layer with its modules, and an arrow where one uses another; the debt in red. Arrows to the lowest layer
    would hide the others: nearly all use it."""
    layers = rules["layers"]
    lowest = next(iter(layers))
    layer_of = {name: layer for layer, each in layers.items() for name in each["modules"]}
    debt = _debt(rules)
    lines = ["```mermaid", "flowchart TB"]
    for layer in reversed(layers):
        names = [name.removeprefix(f"{layer}/") for name in layers[layer]["modules"]]
        rows = [", ".join(names[at : at + 3]) for at in range(0, len(names), 3)]
        lines.append(f'  {_node(layer)}["<b>{layer}</b><br/>{"<br/>".join(rows)}"]')
    counts: dict[Edge, int] = {}
    for user, used in _edges(modules) - debt:
        if layer_of[user] != layer_of[used] and (layer_of[used] != lowest or len(layers) < 4):
            pair = (layer_of[user], layer_of[used])
            counts[pair] = counts.get(pair, 0) + 1
    order = list(layers)
    told = 0
    if len(layers) >= 4:
        lines.append(f"  {_node(order[1])} ==>|all layers| {_node(lowest)}")
        told += 1
    for user, used in sorted(counts, key=lambda pair: (-order.index(pair[0]), -order.index(pair[1]))):
        lines.append(f"  {_node(user)} -->|{counts[user, used]}| {_node(used)}")
        told += 1
    wrong = sorted({(layer_of[user], layer_of[used]) for user, used in debt if layer_of[user] != layer_of[used]})
    for user, used in wrong:
        lines.append(f"  {_node(user)} -.->|debt| {_node(used)}")
        lines.append(f"  linkStyle {told} stroke:#d33,color:#d33")
        told += 1
    return [*lines, "```"]


def _circle_diagram(modules: dict[str, Module], rules: dict[str, Any]) -> list[str]:
    groups = circles(_edges(modules))
    if not groups:
        return ["No module uses another in a circle."]
    debt = _debt(rules)
    inside = set().union(*groups)
    lines = [f"{len(inside)} modules use one another in a circle, because of the {len(debt)} uses in red.", ""]
    lines += ["```mermaid", "flowchart LR"]
    for index, (user, used) in enumerate(sorted(debt)):
        lines.append(f"  {_node(user)}[{user}] -.-> {_node(used)}[{used}]")
        lines.append(f"  linkStyle {index} stroke:#d33")
    return [*lines, "```"]


def _table(modules: dict[str, Module], rules: dict[str, Any]) -> Iterator[str]:
    for layer, each in reversed(rules["layers"].items()):
        yield f"\n**{layer}**: {each['what']}\n"
        yield "| Module | What it is for | Uses |"
        yield "|---|---|---|"
        for name in each["modules"]:
            yield f"| `{name}` | {modules[name].purpose} | {', '.join(sorted(modules[name].uses)) or '–'} |"


def _overview(code: dict[str, dict[str, Module]], root: Path) -> list[str]:
    build = (root / "ui" / "build.mjs").read_text(encoding="utf-8")
    listed = re.search(r"const bundles = \{(.*?)\};", build, re.DOTALL)
    assert listed is not None, "ui/build.mjs has no list of bundles"
    bundles = [f"{name}.js" for name in re.findall(r'"([\w-]+)":', listed[1])]
    used = [name for name in code["engine"] if name != "engine"]
    return [
        "```mermaid",
        "flowchart LR",
        '  anki["Anki<br/>editor, review screen, browser"]',
        f'  python["Python, {ADDON}<br/>{len(code["python"])} modules"]',
        f'  page["The pages, ui/<br/>{"<br/>".join(bundles)}"]',
        f'  engine["The engine, engine/<br/>a process of its own<br/>crates: {", ".join(used)}"]',
        '  media[("Anki\'s media folder")]',
        '  anki -->|"hooks"| python',
        '  python -->|"scripts and events, bridge.schema.json"| page',
        '  page -->|"commands, bridge.schema.json"| python',
        '  python -->|"jobs as JSON lines, engine.schema.json"| engine',
        '  engine -->|"progress and results"| python',
        "  engine -->|reads| media",
        '  python -->|"puts new files into it"| media',
        "```",
    ]


def written(code: dict[str, dict[str, Module]], rules: dict[str, Any], root: Path = ROOT) -> str:
    lines = [
        "# Architecture",
        "",
        "Written by `scripts/dev.py architecture` from the code and its rules, [architecture.toml](architecture.toml).",
        "Do not edit: `scripts/dev.py check` fails when this file, the rules and the code differ.",
        "",
        "## The whole",
        "",
        *_overview(code, root),
    ]
    titles = {
        "python": f"Python (`{ADDON}/`)",
        "ui": "The pages (`ui/src/`)",
        "engine": "The engine (`engine/crates/`)",
    }
    for part, title in titles.items():
        lines += ["", f"## {title}", "", rules[part]["what"], "", *_layers_diagram(code[part], rules[part])]
        if part == "python":
            lines += ["", "### What is still to untangle", "", *_circle_diagram(code[part], rules[part])]
        lines += ["", "### Modules", *_table(code[part], rules[part])]
        if only := rules[part].get("only"):
            lines += ["", "### What only some may use", "", "| What | Who |", "|---|---|"]
            lines += [f"| `{what}` | {', '.join(f'`{each}`' for each in users)} |" for what, users in only.items()]
    return "\n".join(lines) + "\n"


def main(*, only_check: bool, root: Path = ROOT) -> list[str]:
    """Writes the document, or tells how it, the rules and the code differ."""
    rules = tomllib.loads(RULES.read_text(encoding="utf-8"))
    code = read(root)
    wrong = [f"{part}: {fault}" for part, modules in code.items() for fault in faults(modules, rules[part])]
    if wrong:
        return wrong
    text = written(code, rules, root)
    if not only_check:
        WRITTEN.write_text(text, encoding="utf-8")
    elif not WRITTEN.exists() or WRITTEN.read_text(encoding="utf-8") != text:
        return ["docs/ARCHITECTURE.md is not up to date: run scripts/dev.py architecture"]
    return []


if __name__ == "__main__":  # the facts, for writing rules
    print(
        json.dumps({part: {name: sorted(each.uses) for name, each in found.items()} for part, found in read().items()})
    )
