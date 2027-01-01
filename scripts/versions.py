"""The versions of Anki, Python and Qt: `dev.py versions` writes what is derived, with --check it only looks.

Each has one source: the oldest Anki is manifest.json's, the newest that is tested requirements-dev.txt's, Python is
pyproject.toml's. The Qt that an Anki brings its users stands in its own package, which the installed Ankis of
.venv-tests are asked for, and goes into the table of docs/spec/KNOWLEDGE.md. Wherever else one of them is written it
has to be the same (tests/unit/test_versions.py); tests/e2e/test_versions.py asks each Anki on GitHub."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "docs" / "spec" / "KNOWLEDGE.md"
BEGIN, END = "<!-- written by dev.py versions -->", "<!-- until here -->"
HEAD = "| Anki | Python | Qt | Qt WebEngine |\n|---|---|---|---|\n"
# "qt" is what Anki's installer takes; `aqt[qt6]`, as the tests have it, takes the newest there is.
ASK = """
import re, sys
from importlib.metadata import requires, version
pins = dict(re.findall(r"^(pyqt6-(?:webengine-)?qt6)==([0-9.]+); extra == .qt.$", "\\n".join(requires("aqt")), re.M))
print(version("aqt"), "{}.{}".format(*sys.version_info), pins["pyqt6-qt6"], pins["pyqt6-webengine-qt6"])
"""
# Where else they are written: the file, and what stands around the version there.
PLACES = {
    "oldest": [
        ("README.md", r"Anki (\S+) or newer"),
        ("README.md", r"badge/Anki-([\d.]+)%2B"),
        ("README.md", r"\[!\[Anki ([\d.]+)\+\]"),
        ("docs/spec/SPEC.md", r"\*\*Platforms:\*\* Anki (\S+) and newer"),
        ("docs/spec/SPEC.md", r"\| (\S+) \(the minimum\), latest stable"),
        ("docs/spec/SPEC.md", r"Acceptance on ([\d.]+), latest stable"),
    ],
    "oldest on PyPI": [  # which writes no zero before the month
        (".github/workflows/linux.yml", r'anki: \["([\d.]+)", stable, beta\]'),
        (".github/workflows/windows.yml", r'options: \["([\d.]+)", stable, beta\]'),
        (".github/workflows/mac-intel.yml", r'options: \["([\d.]+)", stable, beta\]'),
        (".github/workflows/mac-apple.yml", r'options: \["([\d.]+)", stable, beta\]'),
        (".github/workflows/one.yml", r'options: \["([\d.]+)", stable, beta\]'),
        (".github/workflows/nightly.yml", r"for anki in ([\d.]+) stable beta"),
        ("scripts/pipeline.py", r'for anki in \("([\d.]+)", "beta"\)'),
        ("scripts/pipeline.py", r'"stable", "([\d.]+)", "beta"'),
    ],
    "stable": [
        ("requirements-dev.txt", r"(?m)^anki==(\S+)"),
        ("AGENTS.md", r"in `.venv-tests/venv`: Anki ([\d.]+[\d])"),
        ("docs/spec/SPEC.md", r"`.venv-tests/venv`, with Anki ([\d.]+[\d])"),
    ],
    "python": [
        ("pyproject.toml", r'pythonVersion = "([\d.]+)"'),
        ("CONTRIBUTING.md", r"You need Python ([\d.]+[\d])"),
        ("AGENTS.md", r"Anki for tests is in .* Python ([\d.]+[\d])"),
        ("scripts/dev.py", r'"--python", "([\d.]+)"'),
        ("scripts/mutants.py", r'"--python", "([\d.]+)"'),
        (".github/actions/tools/action.yml", r'python-version: "([\d.]+)"'),
        (".github/workflows/engine-windows.yml", r'python-version: "([\d.]+)"'),
        (".github/workflows/release.yml", r'python-version: "([\d.]+)"'),
        (".github/workflows/weekly.yml", r'python-version: "([\d.]+)"'),
        (".github/workflows/windows.yml", r'python-version: "([\d.]+)"'),
    ],
}


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def sources() -> dict[str, str]:
    point = json.loads(read("addon/snappy_audio_editor/manifest.json"))["min_point_version"]  # 250900
    year, month = point // 10_000, point // 100 % 100
    stable = re.search(r"(?m)^aqt\[qt6\]==(\S+)", read("requirements-dev.txt"))
    assert stable, "requirements-dev.txt names no Anki"
    python = tomllib.loads(read("pyproject.toml"))["project"]["requires-python"].removeprefix(">=")
    return {
        "oldest": f"{year}.{month:02}",
        "oldest on PyPI": f"{year}.{month}",
        "stable": stable[1],
        "python": python,
    }


def table() -> list[tuple[str, ...]]:
    """Anki, Python, Qt and its WebEngine, a row for each Anki."""
    text = TABLE.read_text(encoding="utf-8").split(BEGIN)[1].split(END)[0]
    rows = [tuple(cell.strip() for cell in line.strip("|").split("|")) for line in text.strip().splitlines()]
    return rows[2:]


def wrong() -> list[str]:
    """Each place where another version stands than in its source, or none at all."""
    known, found = sources(), []
    for which, places in PLACES.items():
        for path, pattern in places:
            there = set(re.findall(pattern, read(path)))
            if there != {known[which]}:
                found.append(f"{path}: {pattern} finds {sorted(there) or 'nothing'}, {which} is {known[which]}")
    ankis = [row[0] for row in table()]
    found += [
        f"KNOWLEDGE.md's table has no Anki {known[each]}"
        for each in ("oldest on PyPI", "stable")
        if known[each] not in ankis
    ]
    found += [
        f"KNOWLEDGE.md's table: Anki {row[0]} has Python {row[1]}" for row in table() if row[1] != known["python"]
    ]
    return found


def ask(python: str) -> tuple[str, ...]:
    """The row of the Anki that this Python has."""
    done = subprocess.run([python, "-c", ASK], capture_output=True, text=True, check=True)
    return tuple(done.stdout.split())


def write(pythons: list[str]) -> None:
    rows = []
    for python in pythons:
        rows.append("| " + " | ".join(ask(python)) + " |\n")
    before, rest = TABLE.read_text(encoding="utf-8").split(BEGIN)
    TABLE.write_text(f"{before}{BEGIN}\n{HEAD}{''.join(rows)}{END}{rest.split(END)[1]}", encoding="utf-8")


def main(pythons: list[str], only_check: bool) -> int:
    if not only_check:
        write(pythons)
    found = wrong()
    print("\n".join(found) or "every version is the one of its source", file=sys.stderr if found else sys.stdout)
    return 1 if found else 0
