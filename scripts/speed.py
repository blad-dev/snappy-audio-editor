"""Is the add-on slower, or does it need more memory, than its last release?

`dev.py speed`, and each night on every system.

The limits of docs/limits.toml are for a computer like the owner's. GitHub's computers are slower, each by another
factor and differently from hour to hour, so no fixed limit says anything there. Here the last release and this commit
are measured in turn on the same computer, with the same tests (tests/perf), and only what is clearly worse is told."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

import release

ROOT = release.ROOT
# Of the last release, with the script that builds its pages; the tests and the other tools are this commit's.
PARTS = ("addon", "ui/src", "ui/build.mjs", "contracts")
RESULTS = "e2e-artifacts/perf.json"
FACTOR, LEAST = 1.2, {"ms": 1.0, "MB": 3.0}  # less is nothing that anybody feels, and often chance

Values = dict[str, list[float]]  # what was measured with its unit, and the value of each round


@dataclass(frozen=True)
class Compared:
    what: str
    old: float
    new: float
    more: bool


def measured(results: list[dict[str, object]]) -> dict[str, float]:
    """The medians a user waits for, the engine's own times, and the memory. Not P7, whose longest call of thousands is
    chance, and not what Anki takes alone."""
    return {
        f"{row['id']} {row['what']}, {row['unit']}": float(str(row["value"]))
        for row in results
        if row["unit"] in LEAST
        and row["id"] != "P7"
        and ("(info)" not in str(row["what"]) or "'s own" in str(row["what"]))
    }


def compare(old: Values, new: Values) -> list[Compared]:
    """More is what was more in each round than in any of the last release's, and clearly so: a computer that was busy
    for one round alone makes nothing slower. What only one of the two has is left out."""
    found = []
    for what in [each for each in new if each in old]:
        before, after = statistics.median(old[what]), statistics.median(new[what])
        least = LEAST[what.rpartition(", ")[2]]
        more = min(new[what]) > max(old[what]) and after >= before * FACTOR and after - before >= least
        found.append(Compared(what, before, after, more))
    return found


def table(rows: list[Compared], tag: str, where: str) -> str:
    worse = sum(row.more for row in rows)
    lines = [f"### Speed and memory on {where}: {worse or 'nothing'} of {len(rows)} worse than {tag}", ""]
    lines += [f"| median of the rounds | {tag} | now | |", "|---|---:|---:|---|"]
    for row in sorted(rows, key=lambda row: not row.more):
        lines.append(f"| {row.what} | {row.old:.1f} | {row.new:.1f} | {'**worse**' if row.more else ''} |")
    return "\n".join(lines) + "\n"


def last_release() -> str:
    """The newest release before this commit."""
    tags = release.git("tag", "--list", "v*", "--merged", "HEAD^", "--sort=-creatordate").split()
    if not tags:
        raise SystemExit("no release before this commit is known here (git fetch --tags)")
    return tags[0]


def _engine(tag: str, folder: Path, target: str) -> None:
    """The engine that ``tag`` came with: this one if its sources are the same, else its pack from the release."""
    name = "snappy-engine.exe" if target.endswith("win32") else "snappy-engine"
    place = folder / "engine" / "target" / "release"
    place.mkdir(parents=True, exist_ok=True)
    build = release.build_folder(target).relative_to(ROOT)
    shutil.copytree(ROOT / build / "prefix" / "bin", folder / build / "prefix" / "bin", dirs_exist_ok=True)
    for library in release.libraries(target):
        (folder / library.relative_to(ROOT)).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(library, folder / library.relative_to(ROOT))
    if subprocess.run(["git", "diff", "--quiet", tag, "HEAD", "--", "engine"], cwd=ROOT, check=False).returncode == 0:
        shutil.copy2(ROOT / "engine" / "target" / "release" / name, place / name)
        return
    source = release.git("show", f"{tag}:addon/snappy_audio_editor/runtime.py")
    version = next(line.split('"')[1] for line in source.splitlines() if line.startswith("ENGINE_VERSION = "))
    page = f"{release.REPOSITORY}/releases/download/engine-v{version}"
    pack = json.loads(release.download(f"{page}/engine.lock.json"))["packs"][target]
    data = release.download(pack["url"])
    if hashlib.sha256(data).hexdigest() != pack["sha256"]:
        raise SystemExit(f"the pack of engine {version} is not the one it should be")
    with zipfile.ZipFile(io.BytesIO(data)) as packed:
        inside = next(each for each in packed.namelist() if each.rpartition("/")[2] == name)
        (place / name).write_bytes(packed.read(inside))
    (place / name).chmod(0o755)


def prepare(tag: str, folder: Path, target: str) -> None:
    """``tag``'s add-on, pages and engine in ``folder``, with the tests and tools of this commit."""
    subprocess.run(["git", "worktree", "add", "--force", "--detach", str(folder), "HEAD"], cwd=ROOT, check=True)
    subprocess.run(["git", "rm", "-rq", "--", *PARTS], cwd=folder, check=True)
    subprocess.run(["git", "checkout", "-q", tag, "--", *PARTS], cwd=folder, check=True)
    try:
        (folder / "ui" / "node_modules").symlink_to(ROOT / "ui" / "node_modules", target_is_directory=True)
    except OSError:  # Windows lets not everybody make one
        shutil.copytree(ROOT / "ui" / "node_modules", folder / "ui" / "node_modules")
    subprocess.run([shutil.which("node") or "node", "build.mjs"], cwd=folder / "ui", check=True)
    _engine(tag, folder, target)


def measure(python: str, folder: Path, env: dict[str, str]) -> dict[str, float]:
    results = folder / RESULTS
    results.unlink(missing_ok=True)
    options = ("-q", "-p", "no:randomly", "--tb=short")
    done = subprocess.run([python, "-m", "pytest", *options, "tests/perf"], cwd=folder, env=env, check=False)
    if done.returncode or not results.exists():
        raise SystemExit(f"the speed tests could not be run in {folder}")
    return measured(json.loads(results.read_text(encoding="utf-8"))["results"])


def main(python: str, env: dict[str, str], target: str, rounds: int) -> int:
    tag = last_release()
    if subprocess.run(["git", "diff", "--quiet", tag, "--", *PARTS, "engine"], cwd=ROOT, check=False).returncode == 0:
        print(f"the add-on is that of {tag}")
        return 0
    folder = ROOT / "e2e-artifacts" / "last-release"
    env = env | {"SNAPPY_PERF_SLACK": "1000"}  # no limit holds here: they are compared
    old: Values = {}
    new: Values = {}
    try:
        prepare(tag, folder, target)
        for turn in range(2 * rounds):
            if turn == rounds and not any(row.more for row in compare(old, new)):
                break  # what seems slower is looked at as often again: of so many times one is slower by chance
            both = [(folder, old), (ROOT, new)]
            for where, found in both if turn % 2 else reversed(both):  # a computer that gets slower favors neither
                for what, value in measure(python, where, env).items():
                    found.setdefault(what, []).append(value)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(folder)], cwd=ROOT, check=False)
    rows = compare(old, new)
    text = table(rows, tag, target)
    print(text)
    (ROOT / "e2e-artifacts").mkdir(exist_ok=True)
    (ROOT / "e2e-artifacts" / "speed.json").write_text(
        json.dumps({"tag": tag, "old": old, "new": new}, indent=1), "utf-8"
    )
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as page:
            page.write(text)
    sys.stdout.flush()
    return 1 if any(row.more for row in rows) else 0
