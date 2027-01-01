"""Scenarios many times in one real Anki (`dev.py test-new`, and `dev.py test-e2e` on GitHub after a failure).

One failure in a long run says little: here a test says whether it fails always, now and then, or did so once. Its page
writes down meanwhile what happened in it (tests/e2e/event_log.js)."""

from __future__ import annotations

import ast
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = "tests/e2e"
OUT = ROOT / "e2e-artifacts"
MOST = 40  # tests: more is no new test, but a change to all
MINUTES = 15


def _git(*args: str) -> str:
    found = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False, encoding="utf-8")
    return found.stdout if found.returncode == 0 else ""


def changed_lines(diff: str) -> dict[str, set[int]]:
    """Of each file the lines, as they are now, that ``git diff -U0`` tells of."""
    found: dict[str, set[int]] = {}
    lines: set[int] = set()
    for line in diff.splitlines():
        if line.startswith("+++ "):
            lines = found.setdefault(line.removeprefix("+++ b/"), set())
        elif hunk := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line):
            first, count = int(hunk[1]), int(hunk[2] or 1)
            lines |= set(range(first, first + max(count, 1)))
    return found


def tests_at(source: str, lines: set[int]) -> list[str]:
    """The tests with one of these lines, their decorators included."""
    found = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            first = min([node.lineno, *(each.lineno for each in node.decorator_list)])
            if lines & set(range(first, (node.end_lineno or node.lineno) + 1)):
                found.append(node.name)
    return found


def changed_since(commit: str) -> list[str]:
    if not _git("rev-parse", "--verify", "-q", f"{commit}^{{commit}}"):
        print(f"{commit} is not known here: a new branch, or its history was rewritten")
        return []
    diff = _git("diff", "-U0", "--diff-filter=d", commit, "HEAD", "--", f"{TESTS}/test_*.py")
    return [
        f"{name}::{test}"
        for name, lines in sorted(changed_lines(diff).items())
        for test in tests_at((ROOT / name).read_text(encoding="utf-8"), lines)
    ]


def _names(node: ast.AST) -> set[str]:
    """All that it mentions: names, attributes, fixtures (by their argument or as text)."""
    found = set()
    for each in ast.walk(node):
        if isinstance(each, ast.Name):
            found.add(each.id)
        elif isinstance(each, ast.Attribute):
            found.add(each.attr)
        elif isinstance(each, ast.arg):
            found.add(each.arg)
        elif isinstance(each, ast.Constant) and isinstance(each.value, str) and each.value.isidentifier():
            found.add(each.value)
    return found


def _for_all(node: ast.stmt) -> bool:
    """A hook of pytest, or a fixture that every test gets without naming it."""
    if not isinstance(node, ast.FunctionDef):
        return False
    return node.name.startswith("pytest_") or any("autouse" in ast.unparse(each) for each in node.decorator_list)


def affected(sources: dict[str, str], lines: dict[str, set[int]]) -> list[str]:
    """The tests that a change reaches, through whatever helpers, the nearest first. After a change to what every test
    uses unnamed, the first test of each file, too."""
    nodes = [(file, node) for file, source in sources.items() for node in ast.parse(source).body]
    defines = []
    for _, node in nodes:
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            defines.append({node.name})
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            defines.append({each.id for target in targets for each in ast.walk(target) if isinstance(each, ast.Name)})
        else:
            defines.append(set())
    uses = [_names(node) for _, node in nodes]

    def first(node: ast.stmt) -> int:
        return min([node.lineno, *(each.lineno for each in getattr(node, "decorator_list", []))])

    reached = [
        index
        for index, (file, node) in enumerate(nodes)
        if defines[index] and lines.get(file, set()) & set(range(first(node), (node.end_lineno or node.lineno) + 1))
    ]
    everywhere = any(_for_all(nodes[index][1]) for index in reached)
    at = 0
    while at < len(reached):
        names = defines[reached[at]]
        reached += [
            index for index in range(len(nodes)) if index not in reached and defines[index] and names & uses[index]
        ]
        everywhere = everywhere or _for_all(nodes[reached[at]][1])
        at += 1

    def name(index: int) -> str:
        file, node = nodes[index]
        return f"{file}::{getattr(node, 'name', '')}"

    def is_test(index: int) -> bool:
        """A helper can be called test_id: pytest looks for tests only in files named so, too."""
        file, _, test = name(index).partition("::")
        return file.rpartition("/")[2].startswith("test_") and test.startswith("test_")

    found = [name(index) for index in reached if is_test(index)]
    if everywhere:
        tests = [name(index) for index in range(len(nodes)) if is_test(index)]
        found += list({test.partition("::")[0]: test for test in reversed(tests)}.values())[::-1]
    return list(dict.fromkeys(found))


def affected_since(commit: str) -> list[str]:
    diff = _git("diff", "-U0", "--diff-filter=d", commit, "HEAD", "--", f"{TESTS}/*.py")
    sources = {
        path.relative_to(ROOT).as_posix(): path.read_text("utf-8") for path in sorted((ROOT / TESTS).glob("*.py"))
    }
    return affected(sources, changed_lines(diff))


def share(tests: list[str], part: str) -> list[str]:
    """Those of part ``part``, as "1/2". Tests of one file, which take about as long, go to all parts."""
    if len(tests) > MOST:
        print(f"{len(tests)} tests: only the first {MOST} are repeated")
    turn, count = map(int, part.split("/"))
    return tests[:MOST][turn - 1 :: count]


def named(test: str) -> list[str]:
    """A test by its name, with or without its file: "test_x[new-a]"."""
    if "::" in test:
        return [test]
    head = re.compile(rf"^def {re.escape(test.partition('[')[0])}\(", re.MULTILINE)
    files = sorted((ROOT / TESTS).glob("test_*.py"))
    return [f"{TESTS}/{path.name}::{test}" for path in files if head.search(path.read_text(encoding="utf-8"))]


def _results() -> list[tuple[str, str]]:
    path = OUT / "results.txt"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [(how, name) for how, _, name in (line.partition("\t") for line in lines)]


def failed() -> list[str]:
    """The tests that failed in the last run; if it died, the one it died in."""
    names = list(dict.fromkeys(name for how, name in _results() if how == "failed"))
    order = OUT / "order.txt"
    if not names and order.exists():
        names = [line for line in order.read_text(encoding="utf-8").splitlines() if line.startswith(TESTS)][-1:]
    return [name for name in names if name.startswith(TESTS)]


def verdict(results: list[tuple[str, str]], times: int) -> tuple[list[str], bool]:
    """A line for each test, and whether none failed."""
    ran: Counter[str] = Counter()
    bad: Counter[str] = Counter()
    seen: set[str] = set()
    for how, name in results:
        test = name.partition("#")[0]
        if name not in seen:
            ran[test] += 1
        seen.add(name)
        bad[test] += how == "failed"
    lines = []
    for test, count in ran.items():
        red = min(bad[test], count)
        word = "not once" if not red else "always" if red == count else "sometimes"
        short = "" if count >= times else f", stopped before {times}"
        lines.append(f"{test}: failed {word} ({red} of {count}{short})")
    return lines, not any(bad.values())


def missing(tests: list[str], results: list[tuple[str, str]], times: int) -> list[str]:
    """Those of ``tests``, with or without their parameters, that ran fewer than ``times`` times."""
    ran: dict[str, set[str]] = {}
    for _how, name in results:
        ran.setdefault(name.partition("#")[0], set()).add(name)
    short = []
    for test in tests:
        counts = [len(names) for each, names in ran.items() if each == test or each.startswith(f"{test}[")]
        if not counts or min(counts) < times:
            short.append(test)
    return short


def slowness(options: list[str]) -> list[str]:
    """Of pytest's options the one for a slow computer (tests/e2e/slow.py)."""
    for option, value in zip(options, [*options[1:], ""], strict=True):
        if option == "--slow" or option.startswith("--slow="):
            return ["--slow", option.partition("=")[2] or value]
    return []


def again(
    tests: list[str],
    times: int,
    python: list[str],
    env: dict[str, str],
    minutes: int = MINUTES,
    options: list[str] | None = None,
) -> bool:
    """Runs them; True when all passed each time."""
    if not tests:
        return True
    tests = tests[:MOST]
    order = OUT / "order.txt"
    if order.exists():  # of the run before, for the crash report
        order.replace(OUT / "order-before.txt")
    print(f"+ {len(tests)} tests, {times} times each", flush=True)
    command = [*python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", "--tb=short", f"--times={times}"]
    command += [*(options or []), *tests]
    ended = True
    try:
        code = subprocess.run(
            command, cwd=ROOT, env={**env, "SNAPPY_EVENT_LOG": "1"}, timeout=minutes * 60, check=False
        ).returncode
    except subprocess.TimeoutExpired:
        code, ended = 0, False  # no fault of the tests: what ran counts
    lines, well = verdict(_results(), times)
    if ended and (short := missing(tests, _results(), times)):
        lines += [f"{test}: did not run {times} times" for test in short]
        well = False
    elif not ended and (none := missing(tests, _results(), 1)):
        lines += [f"{test}: did not run at all" for test in none]
        well = False
    if code not in (0, 1):
        lines.append(f"the run ended with {code}")
    if not ended:
        lines.append(f"stopped after {minutes} minutes")
    print("\n".join(["", "=== again and again ===", *lines]), flush=True)
    if "GITHUB_ACTIONS" in os.environ:
        for line in lines:
            print(f"::notice title=Repeated::{line}")
    return well and code in (0, 1)
