"""What is different from the last release, beside its sounds (scripts/differences.py)? `dev.py changed`.

The defaults of the settings, the texts and their translations, how undo history and settings are stored, the libraries
and the pictures of every window: each difference is told, and one that tests/diff/other_changes.toml does not explain
is an error, as is an explanation that nothing needs. So nothing changes for users without somebody knowing why.

It reads git alone and takes a second. Speed and memory are compared by scripts/speed.py, each night on every system."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import tomllib
from collections import defaultdict
from typing import Any

import release
from differences import newer

ROOT = release.ROOT
WHY = ROOT / "tests" / "diff" / "other_changes.toml"
ADDON = "addon/snappy_audio_editor"
PICTURES = "tests/screenshots/approved"
STORED = {  # how what users keep is written, by file
    f"{ADDON}/persistent_undo.py": ("DB_FILENAME", "SCHEMA_VERSION", "_COLUMNS", "_SCHEMA"),
}
SHOWN = 12  # names of each kind and entry in the report

Facts = dict[str, str]  # a name such as "setting: play_on_open", and what stands for its value


def read(tag: str, path: str) -> str:
    """The file as ``tag`` has it, or as it is now without one; empty when there is none."""
    if not tag:
        file = ROOT / path
        return file.read_text(encoding="utf-8") if file.is_file() else ""
    done = subprocess.run(["git", "show", f"{tag}:{path}"], cwd=ROOT, capture_output=True, check=False)
    return done.stdout.decode("utf-8") if done.returncode == 0 else ""


def settings(text: str) -> Facts:
    return {f"setting: {name}": json.dumps(value, sort_keys=True) for name, value in json.loads(text or "{}").items()}


def texts(language: str, text: str) -> Facts:
    """Every text is English in the code and the key of each translation."""
    found: dict[str, Any] = json.loads(text or "{}")
    return {f"text: {name}": "there" for name in found} | {
        f"translation: {language}: {name}": json.dumps(value, ensure_ascii=False) for name, value in found.items()
    }


def stored(path: str, text: str) -> Facts:
    wanted, found = STORED[path], {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in wanted:
            found[f"stored: {path.rpartition('/')[2]} {node.targets[0].id}"] = ast.unparse(node.value)
    return found


def libraries(sources: str, crates: str, packages: str) -> Facts:
    found = {f"library: {line.split()[0]}": line.split()[1] for line in sources.splitlines() if line[:1] not in "# "}
    versions: dict[str, list[str]] = defaultdict(list)
    for crate in tomllib.loads(crates).get("package", []):
        if "source" in crate:  # the others are ours
            versions[crate["name"]].append(crate["version"])
    found |= {f"library: crate {name}": ", ".join(sorted(each)) for name, each in versions.items()}
    return found | {f"library: npm {name}": v for name, v in json.loads(packages).get("dependencies", {}).items()}


def pictures(tag: str) -> Facts:
    """Each approved picture by the number that git gives its content."""
    listed = release.git("ls-tree", "-r", tag or "HEAD", "--", PICTURES).splitlines()
    return {f"picture: {line.split(PICTURES + '/')[1]}": line.split()[2] for line in listed}


def facts(tag: str) -> Facts:
    found = settings(read(tag, f"{ADDON}/config.json"))
    for folder in (ADDON, "ui"):
        for file in sorted((ROOT / folder / "locales").glob("*.json")):
            found |= texts(file.stem, read(tag, f"{folder}/locales/{file.name}"))
    for path in STORED:
        found |= stored(path, read(tag, path))
    lists = ("engine/third_party/sources.lock", "engine/Cargo.lock", "ui/package.json")
    found |= libraries(*(read(tag, path) for path in lists))
    return found | pictures(tag)


def differences(old: Facts, new: Facts) -> Facts:
    """What is new, gone or another. The translation of a text that is new or gone goes with the text."""
    found = {}
    for name in sorted(old.keys() | new.keys()):
        before, now = old.get(name), new.get(name)
        if before == now:
            continue
        kind, _, rest = name.partition(": ")
        if kind == "translation" and (before is None or now is None):
            text = f"text: {rest.partition(': ')[2]}"
            if (text in old) != (text in new):
                continue
        short = name.startswith(("setting", "library"))
        found[name] = (
            "new" if before is None else "gone" if now is None else f"{before} → {now}" if short else "another"
        )
    return found


def _fits(pattern: str, name: str) -> bool:
    return re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), name, re.DOTALL) is not None


def judge(found: Facts, reasons: list[dict[str, Any]], old: str) -> tuple[Facts, list[tuple[str, Facts]], list[str]]:
    """What nobody explained, what is explained by which reason, and patterns newer than ``old`` that nothing needs."""
    left, explained, idle = dict(found), [], []
    for each in reasons:
        if newer(each["version"]) <= newer(old):
            continue
        for_this: Facts = {}
        for pattern in each["what"]:
            fitting = {name: how for name, how in found.items() if _fits(pattern, name)}
            if not fitting:
                idle.append(f"{pattern} ({each['why']})")
            for_this |= fitting
        for name in for_this:
            left.pop(name, None)
        explained.append((each["why"], for_this))
    return left, explained, idle


def _lines(found: Facts, most: int) -> list[str]:
    lines = [f"- {name}: {how}".replace("\n", " ")[:300] for name, how in found.items()]
    return lines[:most] + ([f"- and {len(lines) - most} more"] if len(lines) > most else [])


def report(left: Facts, explained: list[tuple[str, Facts]], idle: list[str], tag: str) -> str:
    count = sum(len(found) for _, found in explained) + len(left)
    lines = [f"### Everything else beside {tag}: {count} differences, {len(left)} that nobody explained", ""]
    if left:
        lines += [*_lines(left, 200), "", f"Each needs its reason in {WHY.relative_to(ROOT)}, or has to go.", ""]
    if idle:
        lines += ["Explained, but nothing is different:", "", *(f"- {each}" for each in idle), ""]
    for why, found in explained:
        lines += [f"**{why}**", "", *_lines(found, SHOWN), ""]
    return "\n".join(lines)


def main(tag: str = "") -> int:
    from speed import last_release

    tag = tag or last_release()
    reasons = tomllib.loads(WHY.read_text(encoding="utf-8")).get("change", [])
    left, explained, idle = judge(differences(facts(tag), facts("")), reasons, tag)
    text = report(left, explained, idle, tag)
    print(text)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")
    return 1 if left or idle else 0
