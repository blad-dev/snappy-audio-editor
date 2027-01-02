"""Perf harness in real Anki (docs/limits.toml). Reuses the e2e fixtures and reports every limit.

`scripts/dev.py perf [--slack N]` runs it. Each test records its numbers before it asserts,
so the summary shows every measured limit, also when one fails.
"""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

import pytest

from tests.e2e.conftest import *  # noqa: F403 - the e2e fixtures and hooks
from tests.e2e.conftest import (  # * leaves names with _ out; without these a modal window waits for a click forever
    ROOT,
    _fail_on_unexpected_error_channels,  # noqa: F401
    _guard_unfaked_native_playback,  # noqa: F401
    _no_modal_dialogs,  # noqa: F401
)
from tests.perf import report

os.environ["SNAPPY_EVENT_LOG"] = "0"  # every step that is told takes time
SLACK = float(os.environ.get("SNAPPY_PERF_SLACK", "1"))
# P9 needs exact JS heap numbers and a forced collection before each sample. Anki sets no
# Chromium flags of its own with its default (OpenGL) driver, so this adds and removes nothing.
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(
    filter(None, [os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS"), "--enable-precise-memory-info --js-flags=--expose-gc"])
)
LIMITS = tomllib.loads((ROOT / "docs" / "limits.toml").read_text(encoding="utf-8"))
RESULTS: list[dict[str, object]] = []


def record(key: str, what: str, value: float, unit: str = "ms", *, noise: float = 0, seconds: float = 0) -> bool:
    """Remember one measurement; True when it holds (with the slack for slow computers, but not for file sizes).
    The key names a limit of docs/limits.toml, as P5.move, or only its group, as P5: then it is for information.
    ``seconds``: the clip's length, for a limit that grows with it."""
    group, _, name = key.partition(".")
    limit = float("inf")
    if name:
        own = LIMITS[group][name]
        assert ("per_second" in own) == bool(seconds), f"{key}: does its limit grow with the clip or not?"
        limit, unit = round(own["most"] + own.get("per_second", 0) * seconds + noise, 2), own["unit"]
    holds = value <= limit * (1 if unit == "KB" else SLACK)
    RESULTS.append(
        {"id": group, "key": key, "what": what, "value": round(value, 3), "limit": limit, "unit": unit, "holds": holds}
    )
    return holds


def check(*limit_ids: str) -> None:
    failed = [row for row in RESULTS if row["id"] in limit_ids and not row["holds"]]
    assert not failed, "limits not met: " + "; ".join(
        f"{row['id']} {row['what']}: {row['value']} {row['unit']} > {row['limit']}" for row in failed
    )


@pytest.fixture(scope="session", autouse=True)
def _write_results():
    yield
    out = ROOT / "e2e-artifacts" / "perf.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"slack": SLACK, "results": RESULTS}, indent=1), encoding="utf-8")


def pytest_terminal_summary(terminalreporter) -> None:
    if not RESULTS:
        return
    terminalreporter.section(f"speed limits (slack {SLACK:g})")
    for line in report.lines(RESULTS, SLACK, LIMITS, report.limits_of_the_last_release()):
        terminalreporter.write_line(line)
    terminalreporter.write_line(f"every number: {Path('e2e-artifacts') / 'perf.json'}")
