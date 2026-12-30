"""The scenarios in parts that take about the same time, each on a machine of its own (`dev.py test-e2e --part 1/3`).

tests/e2e/times.json has the seconds of the slow ones, as measured with `--durations=0`; `python scripts/split_tests.py
<its output>` writes it anew. A few tests take half of all the time, so counting them would not do."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path

TIMES = Path(__file__).resolve().parents[1] / "tests" / "e2e" / "times.json"
SLOW = 2.0  # seconds; only these are written down
USUAL = 0.7


def part(tests: Iterable[str], which: str, times: dict[str, float]) -> set[str]:
    """Of ``tests`` those in part ``which``, as "1/3". Every part sees the same list, and so they fit together."""
    number, count = (int(each) for each in which.split("/"))
    if not 1 <= number <= count:
        raise ValueError(f"no part {which}")
    parts: list[set[str]] = [set() for _ in range(count)]
    filled = [0.0] * count
    for test in sorted(set(tests), key=lambda each: (-times.get(each, USUAL), each)):
        least = filled.index(min(filled))
        parts[least].add(test)
        filled[least] += times.get(test, USUAL)
    return parts[number - 1]


def likely_first(tests: Iterable[str], weak: set[str], changed: set[str], guards: set[str]) -> list[str]:
    """Known to fail (tests/known-failures.toml), then new or changed, then what guards notes and files; the rest as it
    was. A red run is known sooner; a green one takes as long as ever."""

    def rank(test: str) -> int:
        plain = test.partition("[")[0].partition("#")[0]
        file, _, name = plain.partition("::")
        return 0 if name in weak else 1 if plain in changed else 2 if file.rpartition("/")[2] in guards else 3

    return sorted(tests, key=rank)


def measured(output: str) -> dict[str, float]:
    """pytest's list of durations: setup, call and teardown of a test together."""
    times: dict[str, float] = {}
    for seconds, test in re.findall(r"^([\d.]+)s (?:setup|call|teardown) +(.+)$", output, re.MULTILINE):
        times[test] = times.get(test, 0) + float(seconds)
    return {test: round(seconds, 1) for test, seconds in sorted(times.items()) if seconds >= SLOW}


if __name__ == "__main__":
    found = measured(Path(sys.argv[1]).read_text(encoding="utf-8"))
    TIMES.write_text(json.dumps(found, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(found), "slow scenarios,", round(sum(found.values())), "seconds")
