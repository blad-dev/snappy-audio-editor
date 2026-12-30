"""`dev.py preflight`: about a minute before a push, for what no scenario sees: the package as users get it.

- the engine's rule of a release (.github/version.sh): what is committed fits the engine that is released;
- the packed add-on in a new Anki, with the engine of engine/target/release. The engine comes while the user opens a
  note, each time at another moment: on 2026-12-29 the buttons stayed locked when it came just then;
- the update from the last published version (update_install.py). Its files are fetched once, into dist/published."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "dist" / "published"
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


def published(target: str) -> tuple[Path, Path]:
    """The add-on that users have now, and its engine."""
    import release
    from update_install import constant

    def gh(*args: str) -> str:
        where = ["-R", release.REPOSITORY.removeprefix("https://github.com/")]
        return subprocess.run(
            ["gh", "release", *args, *where], capture_output=True, text=True, check=True, timeout=300
        ).stdout

    tags = [line.split("\t")[0] for line in gh("list", "--json", "tagName", "-q", ".[].tagName").splitlines()]
    tag = next(tag for tag in tags if tag.startswith("v"))  # the newest first; others are engines and trials
    PUBLISHED.mkdir(parents=True, exist_ok=True)

    def fetched(name: str, page: str) -> Path:
        if not (PUBLISHED / name).is_file():
            print(f"{name} is fetched once from {page}", flush=True)
            gh("download", page, "-p", name, "-D", str(PUBLISHED))
        return PUBLISHED / name

    addon = fetched(f"snappy-audio-editor-{tag[1:]}.ankiaddon", tag)
    version = constant(addon, "ENGINE_VERSION")
    return addon, fetched(f"snappy-engine-{version}-{target}.zip", f"engine-v{version}")


def in_anki(command: list[str], env: dict[str, str]) -> Callable[[], str]:
    """A script of this folder that says "good" at its end."""

    def run() -> str:
        with tempfile.TemporaryFile() as said:
            # A group of its own: with an Anki that hangs go its player and its engine.
            group = subprocess.Popen(
                command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=said, start_new_session=True
            )
            try:
                code, note = group.wait(SECONDS), ""
            except subprocess.TimeoutExpired:
                code, note = 1, f"stopped after {SECONDS} s\n"
                if sys.platform == "win32":
                    group.kill()
                else:
                    os.killpg(group.pid, signal.SIGKILL)
                group.wait()
            said.seek(0)
            text = said.read().decode("utf-8", "replace")
        well = code == 0 and ": good" in text
        return "" if well else note + (text or f"ended with {code} and said nothing")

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
        fresh, update = (str(ROOT / "scripts" / name) for name in ("fresh_install.py", "update_install.py"))
        parts: list[Part] = []
        for moment in MOMENTS:
            command = [*python, fresh, str(addon), "--engine", str(engine), "--arrives", str(moment)]
            parts.append((f"a new Anki, its engine comes {moment} s after the note", in_anki(command, env)))

        def updated() -> str:
            old, its_engine = published(target)
            packs = ["--engines", str(its_engine), str(engine)]
            return in_anki([*python, update, str(old), str(addon), *packs], env)()

        parts.insert(0, ("the update from the last published version keeps everything", updated))
        well &= told(parts)
    print(f"{'ready to push' if well else 'NOT ready to push'}, {time.monotonic() - started:.0f} s")
    return well
