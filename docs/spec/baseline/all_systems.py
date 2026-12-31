"""The original add-on (tag original-1.9) and this one on the same computer: how long does a user wait?

Run once on each system, as the original does not change: python docs/spec/baseline/all_systems.py <system>.
The results are in BASELINE.md."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "e2e-artifacts"
# What the original's measurement calls it: what it is, and the beginning of its name in our own speed test.
FREEZE = "longest page freeze per switch, one file each, with add-on minus alone"
WAITS = {
    "freeze": ("A card is shown: longest freeze of the page beyond Anki's own", FREEZE),
    "play": ("Play: click until it plays", "Play: click"),
    "graph": ("Graph of 3 s: click until drawn", "Graph on a 3 s clip"),
    "faster": ("Faster, 3 s: click until the field has the new file", "Faster on a 3 s clip"),
}
OURS = "(p1_p2 and one) or p3_click or p5_graph or p6_play_click"


def run(*command: object, cwd: Path = ROOT, **env: str) -> None:
    print("+", *command, flush=True)
    subprocess.run([str(each) for each in command], cwd=cwd, env=os.environ | env, check=True)


def original(python: str) -> dict[str, float]:
    folder = OUT / "original"
    run("git", "worktree", "add", "--force", "--detach", folder, "original-1.9")
    try:
        npm = shutil.which("npm") or "npm"
        run(npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=folder / "settings_ui")  # to build its pages
        if sys.platform != "linux":  # there it takes the system's ffmpeg
            run(python, "scripts/dev.py", "runtime-install", cwd=folder, ANKI_PYTHON=python)
        shutil.copy(HERE / "measure_waits.py", folder / "e2e" / "test_zz_waits.py")
        shutil.copy(HERE / "nodialog.py", folder / "e2e")
        flags = [os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""), "--js-flags=--expose-gc"]
        env = {
            "AQE_MEASURE_OUT": str(OUT / "original.json"),
            "PYTHONPATH": str(folder / "e2e"),
            "QTWEBENGINE_CHROMIUM_FLAGS": " ".join([*flags, "--autoplay-policy=no-user-gesture-required"]),
        }
        options = ("-p", "nodialog", "-q", "--randomly-seed=1", "--tb=short")
        run(python, "-m", "pytest", "e2e/test_zz_waits.py", *options, cwd=folder, **env)
    finally:
        run("git", "worktree", "remove", "--force", folder)
    return json.loads((OUT / "original.json").read_text(encoding="utf-8"))


def ours(python: str) -> dict[str, float]:
    options = ("-q", "-p", "no:randomly", "--tb=short", "tests/perf", "-k", OURS)
    run(python, "-m", "pytest", *options, SNAPPY_PERF_SLACK="1000")
    results = json.loads((OUT / "perf.json").read_text(encoding="utf-8"))["results"]
    return {
        key: next(row["value"] for row in results if row["what"].startswith(name)) for key, (_, name) in WAITS.items()
    }


def main(system: str) -> None:
    OUT.mkdir(exist_ok=True)
    python = os.environ.get("SNAPPY_ANKI_PYTHON", sys.executable)
    old, new = original(python), ours(python)
    rows = [f"| {system}, ms | original | now |", "|---|---:|---:|"]
    rows += [f"| {what} | {old[key]:.1f} | {new[key]:.1f} |" for key, (what, _) in WAITS.items()]
    text = "\n".join(rows) + "\n"
    print(text)
    (OUT / "original.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
