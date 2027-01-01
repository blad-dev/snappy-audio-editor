"""What a speed run says (owner, 2027-01-01): each result in percent of its limit, which is easy to read and to compare.

The limits stay in ms, MB and KB. What is over 80 % or red also shows its number, and a limit that is not the
last release's says so: the same speed is then another percentage."""

from __future__ import annotations

import math
import subprocess
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
NEAR = 80  # percent: from here on the number itself stands there, too
Limits = dict[str, dict[str, dict[str, Any]]]


def percent(value: float, limit: float) -> str:
    """Close to the limit with one decimal, and never rounded to the other side of it."""
    share = 100 * value / limit
    if not 95 <= share < 105:
        return f"{share:.0f} %"
    tenths = math.ceil(share * 10 - 1e-9) if share > 100 else math.floor(share * 10 + 1e-9)
    return f"{tenths / 10:.1f} %"


def limits_of_the_last_release() -> Limits:
    """{} where git does not have it, as in GitHub's copy of one commit."""

    def git(*args: str) -> str:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False, encoding="utf-8")
        return done.stdout if done.returncode == 0 else ""

    tag = git("describe", "--tags", "--match", "v*", "--abbrev=0").strip()
    return tomllib.loads(git("show", f"{tag}:docs/limits.toml")) if tag else {}


def told_as(limit: dict[str, Any] | None) -> str:
    if limit is None:
        return "none"
    grows = f" + {limit['per_second']:g} per second" if "per_second" in limit else ""
    return f"{limit['most']:g}{grows}"


def lines(rows: list[dict[str, Any]], slack: float, now: Limits, before: Limits) -> list[str]:
    """One line for all that is well, and one for each that is red, near its limit or has another limit."""
    limited = [row for row in rows if math.isfinite(row["limit"])]
    told, shares = [], {}
    for row in limited:
        most = row["limit"] * (1 if row["unit"] == "KB" else slack)
        shares[id(row)] = row["value"] / most if most else float(row["value"] > 0)
        group, _, name = row["key"].partition(".")
        was, is_now = told_as(before.get(group, {}).get(name)), told_as(now[group][name])
        another = "" if not before or was == is_now else f"; the limit is new, it was {was}"
        near = 100 * shares[id(row)] >= NEAR
        if row["holds"] and not near and not another:
            continue
        mark = "RED " if not row["holds"] else "near" if near else "ok  "
        share = percent(row["value"], most) if most else "over"
        slower = f" x {slack:g}" if most != row["limit"] else ""
        number = f"{row['key']}: {row['value']} of {row['limit']:g}{slower} {row['unit']}"
        told.append(f"{mark} {share:>7} {number}, {row['what']}{another}")
    if limited:
        red = sum(not row["holds"] for row in limited)
        closest = max(limited, key=lambda row: shares[id(row)])
        kept = f"all {len(limited)} limits kept" if not red else f"{red} of {len(limited)} limits NOT kept"
        told.append(f"{kept}; the closest is {closest['key']} at {100 * shares[id(closest)]:.0f} %: {closest['what']}")
    return told
