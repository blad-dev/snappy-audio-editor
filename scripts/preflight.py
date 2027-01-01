"""`dev.py preflight`: about a minute before a push, for what no scenario sees: the package as users get it.

- the engine's rule of a release (.github/version.sh): what is committed fits the engine that is released;
- the packed add-on in a new Anki, with the engine of engine/target/release. The engine comes while the user opens a
  note, each time at another moment: on 2026-12-29 the buttons stayed locked when it came just then;
- the update from every published version (update_install.py). Its files are fetched once, into dist/published;
- the scenarios that were written or changed since the last push, once on each Anki version: on 2026-12-31 one waited
  for a page that Anki 25.09 does not have, and GitHub was red for it."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKED = "snappy-checked"  # in .git: the trees that passed, one a line
PUBLISHED = ROOT / "dist" / "published"
MOMENTS = (0.0, 0.1, 0.25, 0.5, 1.0)  # seconds after the window was opened
AT_ONCE = 3
SECONDS = 45  # for one installation, which takes about 10
SCENARIOS = 100  # as many on each Anki; of more, the nearest to the change, and all of them on one Anki
SCENARIO_SECONDS = 6  # for one of them, which takes 2 to 3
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


def _gh(*args: str) -> str:
    import release

    where = ["-R", release.REPOSITORY.removeprefix("https://github.com/")]
    return subprocess.run(
        ["gh", "release", *args, *where], capture_output=True, text=True, check=True, timeout=300
    ).stdout


def releases() -> list[str]:
    """The tags of all published versions, the newest first; other releases are engines and trials."""
    tags = _gh("list", "-L", "500", "--json", "tagName", "-q", ".[].tagName").splitlines()
    return [tag for tag in tags if tag.startswith("v")]


def published(target: str, tag: str = "") -> tuple[Path, Path]:
    """The add-on that users have now, or that of ``tag``, and its engine."""
    from update_install import constant

    tag = tag or releases()[0]
    PUBLISHED.mkdir(parents=True, exist_ok=True)

    def fetched(name: str, page: str) -> Path:
        if not (PUBLISHED / name).is_file():
            print(f"{name} is fetched once from {page}", flush=True)
            _gh("download", page, "-p", name, "-D", str(PUBLISHED))
        return PUBLISHED / name

    addon = fetched(f"snappy-audio-editor-{tag[1:]}.ankiaddon", tag)
    version = constant(addon, "ENGINE_VERSION")
    return addon, fetched(f"snappy-engine-{version}-{target}.zip", f"engine-v{version}")


def says_good(code: int, text: str) -> bool:
    return code == 0 and ": good" in text


def in_anki(
    command: list[str],
    env: dict[str, str],
    is_well: Callable[[int, str], bool] = says_good,
    seconds: float | None = None,
) -> Callable[[], str]:
    """A script of this folder that says "good" at its end, or what else ``is_well``."""

    def run() -> str:
        most = seconds or SECONDS
        with tempfile.TemporaryFile() as said:
            # A group of its own: with an Anki that hangs go its player and its engine.
            group = subprocess.Popen(
                command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=said, start_new_session=True
            )
            try:
                code, note = group.wait(most), ""
            except subprocess.TimeoutExpired:
                code, note = 1, f"stopped after {most} s\n"
                if sys.platform == "win32":
                    group.kill()
                else:
                    os.killpg(group.pid, signal.SIGKILL)
                group.wait()
            said.seek(0)
            text = said.read().decode("utf-8", "replace")
        return "" if is_well(code, text) else note + (text or f"ended with {code} and said nothing")

    return run


def last_push() -> str:
    """The commit that GitHub has, as this clone knows it."""
    import release

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout

    wanted = release.REPOSITORY.removeprefix("https://github.com/")
    for line in git("remote", "-v").splitlines():
        name, url = line.split()[:2]
        if url.removesuffix(".git").endswith(wanted):
            return git("rev-parse", "--verify", "-q", f"{name}/main").strip()
    return ""


def scenarios(tests: list[str], pythons: list[Path], env: dict[str, str]) -> list[Part]:
    """These once on each Anki. One that is not installed here is told: GitHub is then the first to try it."""

    def passed(code: int, text: str) -> bool:
        return code == 0 and re.search(r"\b[0-9]+ (passed|skipped)", text) is not None

    parts: list[Part] = []
    for python in pythons if tests else []:
        where = f"on the Anki of {python.parents[1].name}"
        if not python.exists():
            print(f"      NOT tried {where}, which is not installed here", flush=True)
            continue
        command = [str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", "--tb=short", *tests]
        parts.append(
            (
                f"{len(tests)} scenarios that the changes reach {where}",
                in_anki(command, env, passed, 120 + SCENARIO_SECONDS * len(tests)),
            )
        )
    return parts


def reached_scenarios(tests: list[str], python: Path, others: list[Path], env: dict[str, str]) -> list[Part]:
    """What a change reaches, on each Anki. A change to what all scenarios use can break any one of them, and the last
    in the list as well as the first (2027-01-01, a button too many): then all run, in shares, on the Anki of most."""
    if len(tests) <= SCENARIOS:
        return scenarios(tests, [python, *others], env)
    print(f"      the changes reach {len(tests)} scenarios: about {len(tests) // 45 + 3} minutes", flush=True)
    shares = [part for share in range(AT_ONCE) for part in scenarios(tests[share::AT_ONCE], [python], env)]
    return [*shares, *scenarios(tests[:SCENARIOS], others, env)]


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


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def checks() -> list[Part]:
    """What GitHub's first job would find within minutes."""

    def run(*command: str) -> Callable[[], str]:
        whole = [sys.executable, str(ROOT / "scripts" / "dev.py"), *command]
        return in_anki(whole, dict(os.environ), lambda code, _text: code == 0, 600)

    return [
        ("the static checks", run("check", "--no-rust-build")),
        ("the unit tests", run("test", "--no-rust-build")),
        ("all that differs from the last release is explained", run("changed")),
    ]


def remember() -> None:
    """.githooks/pre-push lets these files through from now on, unless what was checked is not what is committed."""
    if _git("status", "--porcelain", "--untracked-files=no"):
        print("      not everything is committed: a push of this stays locked", flush=True)
        return
    record = Path(_git("rev-parse", "--path-format=absolute", "--git-common-dir")) / CHECKED
    with record.open("a", encoding="utf-8") as file:
        file.write(_git("rev-parse", "HEAD^{tree}") + "\n")


def main(python: list[str], env: dict[str, str], target: str, others: list[Path]) -> bool:
    import repeat_tests

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="snappy-preflight-") as folder:
        well = told([("the engine is the released one, or has a new version", engine_rule), *checks()])
        addon, engine = packed(Path(folder), target)
        env = {**env, "TMPDIR": folder, "TEMP": folder}  # what an Anki that hangs leaves goes with it
        fresh, update = (str(ROOT / "scripts" / name) for name in ("fresh_install.py", "update_install.py"))
        parts: list[Part] = []
        for moment in MOMENTS:
            command = [*python, fresh, str(addon), "--engine", str(engine), "--arrives", str(moment)]
            parts.append((f"a new Anki, its engine comes {moment} s after the note", in_anki(command, env)))

        for tag in reversed(releases()):  # users skip versions
            old, its_engine = published(target, tag)
            command = [*python, update, str(old), str(addon), "--engines", str(its_engine), str(engine)]
            parts.insert(0, (f"the update from {tag} keeps everything", in_anki(command, env)))
        well &= told(parts)
        since = last_push()
        if not since:
            print("      what was changed since the last push is not known: no scenario tried", flush=True)
        reached = repeat_tests.affected_since(since) if since else []
        well &= told(reached_scenarios(reached, Path(python[0]), others, env))
    if well:
        remember()
    print(f"{'ready to push' if well else 'NOT ready to push'}, {time.monotonic() - started:.0f} s")
    return well
