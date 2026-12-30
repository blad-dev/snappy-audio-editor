"""`dev.py preflight`: about a minute before a push, for what no scenario sees: the package as users get it.

- the engine's rule of a release (.github/version.sh): what is committed fits the engine that is released;
- the packed add-on in a new Anki, with the engine of engine/target/release. The engine comes while the user opens a
  note, each time at another moment: on 2026-12-29 the buttons stayed locked when it came just then."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOMENTS = (0.0, 0.1, 0.25, 0.5, 1.0)  # seconds after the window was opened
AT_ONCE = 3
SECONDS = 45  # for one installation, which takes about 10
Part = tuple[str, Callable[[], str]]  # its name; what is wrong, or nothing


def engine_rule() -> str:
    import release

    with tempfile.TemporaryDirectory() as folder:
        env = {
            **os.environ,
            "GITHUB_OUTPUT": str(Path(folder) / "output"),
            "GITHUB_REF_TYPE": "branch",
            "GH_REPO": release.REPOSITORY.removeprefix("https://github.com/"),
        }
        found = subprocess.run(
            ["bash", ".github/version.sh"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=SECONDS,
        )
    return "" if found.returncode == 0 else found.stdout or f"ended with {found.returncode}"


def packed(folder: Path, target: str) -> tuple[Path, Path]:
    """The add-on and its engine, as a release packs them."""
    import release

    program = "snappy-engine.exe" if target.endswith("win32") else "snappy-engine"
    binary = ROOT / "engine" / "target" / "release" / program
    engine = release.pack_engine(binary, target, folder)
    lock = folder / "engine.lock.json"
    lock.write_text(release.lock([engine]), encoding="utf-8")
    return release.pack_addon(lock, folder), engine


def installation(python: list[str], env: dict[str, str], addon: Path, engine: Path, moment: float) -> Callable[[], str]:
    options = ["--engine", str(engine), "--arrives", str(moment)]
    command = [*python, str(ROOT / "scripts" / "fresh_install.py"), str(addon), *options]

    def run() -> str:
        try:
            ended = subprocess.run(
                command,
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            said = error.output or b""
            said = said.decode("utf-8", "replace") if isinstance(said, bytes) else said
            return f"stopped after {SECONDS} s\n{said}"
        well = ended.returncode == 0 and ": good" in ended.stdout
        return "" if well else ended.stdout or f"ended with {ended.returncode} and said nothing"

    return run


def told(parts: list[Part]) -> bool:
    """Runs them, a few at a time, and tells of each; whether all are good."""

    def tried(part: Part) -> str:
        try:
            return part[1]()
        except Exception as error:
            return f"{type(error).__name__}: {error}"

    well = True
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for (name, _), wrong in zip(parts, pool.map(tried, parts), strict=True):
            well = well and not wrong
            print(f"{'BAD ' if wrong else 'good'}  {name}", flush=True)
            if wrong:
                print("\n".join(f"      {line}" for line in wrong.strip().splitlines()[-60:]), flush=True)
    return well


def main(python: list[str], env: dict[str, str], target: str) -> bool:
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="snappy-preflight-") as folder:
        well = told([("the engine is the released one, or has a new version", engine_rule)])
        addon, engine = packed(Path(folder), target)
        env = {**env, "TMPDIR": folder, "TEMP": folder}  # what an Anki that hangs leaves goes with it
        parts: list[Part] = []
        for moment in MOMENTS:
            install = installation(python, env, addon, engine, moment)
            parts.append((f"a new Anki, its engine comes {moment} s after the note", install))
        well &= told(parts)
    print(f"{'ready to push' if well else 'NOT ready to push'}, {time.monotonic() - started:.0f} s")
    return well
