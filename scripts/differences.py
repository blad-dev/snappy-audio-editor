"""Does anything sound different from the last release, or is a graph another? `dev.py diff`.

The last release, add-on and engine as its users have them, and this one make every edit, graph and hum of
scripts/requests_of.py from every recording of tests/corpus. Each difference is told: in the files, byte by byte, in the
numbers the engine answers, in its errors. One that is not in tests/diff/changes.toml, where the owner's yes stands for
it, is an error, and so is an entry there that nothing needs any more. The first files of each are kept to be heard.

Many small changes can add up, each of them approved: `--against v1.0.0` compares with an older release."""

from __future__ import annotations

import itertools
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from queue import Queue
from typing import Any

import numpy as np
import release

ROOT = release.ROOT
CHANGES = ROOT / "tests" / "diff" / "changes.toml"
KEPT = ROOT / "e2e-artifacts" / "differences"
KEPT_CLIPS = 3  # of each case, to be heard
NOT_COMPARED = ("output", "compute_ms", "model_ms", "cached", "louder_db")
NUMBERED = (".ogg", ".oga", ".opus", ".webm", ".mkv")  # FFmpeg gives each such file a number by chance
EXE = ".exe" if sys.platform == "win32" else ""
Requests = dict[str, dict[str, tuple[str, dict[str, Any]]]]  # of each clip and case: the method and its parameters


@dataclass(frozen=True)
class Difference:
    case: str
    clip: str
    what: str


class Engine:
    """An engine over stdio, asked from any thread."""

    def __init__(self, command: list[str]) -> None:
        self._process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env={**os.environ, "SNAPPY_BACKGROUND_WORKERS": "2"},
            text=True,
            encoding="utf-8",
        )
        self._ids = itertools.count(1)
        self._answers: dict[int, Queue[dict[str, Any]]] = {}
        self._lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self._process.stdout
        for line in self._process.stdout:
            message = json.loads(line)
            if "ok" in message or "error" in message:
                self._answers.pop(message["id"]).put(message)
        for waits in list(self._answers.values()):
            waits.put({"error": {"message": "the engine ended"}})

    def ask(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        answer: Queue[dict[str, Any]] = Queue()
        with self._lock:
            request = next(self._ids)
            self._answers[request] = answer
            assert self._process.stdin
            message = {"id": request, "method": method, "params": params, "lane": "background"}
            self._process.stdin.write(json.dumps(message) + "\n")
            self._process.stdin.flush()
        return answer.get(timeout=600)

    def stop(self) -> None:
        self._process.kill()
        self._process.wait()


def told(reply: dict[str, Any], folder: Path) -> Any:
    """What must be the same: the answer without times and without the names of our folders."""
    kept = {key: value for key, value in reply["ok"].items() if key not in NOT_COMPARED} if "ok" in reply else reply
    kept = {key: value for key, value in kept.items() if key != "id"}
    for spelled in (json.dumps(str(folder))[1:-1], str(folder)):
        kept = json.loads(json.dumps(kept).replace(spelled, "FOLDER"))
    return kept


def _first_difference(old: Any, new: Any) -> str:
    if isinstance(old, dict) and isinstance(new, dict):
        if ("error" in old) != ("error" in new):
            one, other = (each.get("error", {}).get("message", "it works") for each in (old, new))
            return f"{one[:150]} → {other[:150]}"
        for key in sorted(old.keys() | new.keys()):
            if old.get(key) != new.get(key):
                return f"{key}: {_first_difference(old.get(key), new.get(key))}"
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        wrong = [index for index in range(len(old)) if old[index] != new[index]]
        return f"{len(wrong)} of {len(old)} values, the first {_first_difference(old[wrong[0]], new[wrong[0]])}"
    return f"{str(old)[:120]} → {str(new)[:120]}"


def sound(path: Path, ffmpeg: Path) -> tuple[int, int, np.ndarray]:
    """Its rate, channels and samples of 24 bits, from -1 to 1."""
    command = [str(ffmpeg), "-v", "error", "-i", str(path), "-c:a", "pcm_s24le", "-f", "wav", "-bitexact", "-"]
    data = subprocess.run(command, check=True, capture_output=True).stdout
    at = data.index(b"fmt ") + 10
    channels, rate = int.from_bytes(data[at : at + 2], "little"), int.from_bytes(data[at + 2 : at + 6], "little")
    body = data[data.index(b"data") + 8 :]
    raw = np.frombuffer(body[: len(body) // 3 * 3], np.uint8).reshape(-1, 3)
    padded = np.zeros((len(raw), 4), np.uint8)
    padded[:, 1:] = raw
    return rate, channels, padded.view("<i4")[:, 0] / 2**31


def _db(samples: np.ndarray) -> float:
    power = float(np.mean(samples**2)) if len(samples) else 0.0
    return 10 * math.log10(power) if power else -math.inf


def heard(old: Path, new: Path, ffmpeg: Path) -> str:
    """How far two files are apart, in words; nothing if they are the same, byte by byte."""
    if old.suffix != new.suffix:
        return f"{old.suffix} became {new.suffix}"
    if old.read_bytes() == new.read_bytes():
        return ""
    (rate, channels, before), (rate_now, channels_now, now) = sound(old, ffmpeg), sound(new, ffmpeg)
    if (rate, channels) != (rate_now, channels_now):
        return f"{rate} Hz, {channels} channels became {rate_now} Hz, {channels_now}"
    sizes = old.stat().st_size, new.stat().st_size
    if np.array_equal(before, now):
        if old.suffix in NUMBERED and sizes[0] == sizes[1]:
            return ""
        return f"the same sound in another file ({sizes[0]} → {sizes[1]} bytes)"
    both = min(len(before), len(now))
    apart = _db(before[:both] - now[:both])
    longer = (len(now) - len(before)) * 1000 / rate / channels
    louder = _db(now) - _db(before) if before.any() and now.any() else 0.0
    return f"what differs is at {apart:.0f} dB, {longer:+.0f} ms, {louder:+.1f} dB loud"


def newer(version: str) -> tuple[int, ...]:
    """To sort versions: 1.0.0b4 before 1.0.0b10 before 1.0.0."""
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", version)
    if not found:
        raise SystemExit(f"{version} is no version")
    return (*map(int, found.groups()[:3]), int(found[4] or 10**6))


def judge(
    found: list[Difference], changes: list[dict[str, Any]], old: str
) -> tuple[list[Difference], list[Difference], list[dict[str, Any]]]:
    """Which differences nobody approved, which are, and which entries newer than ``old`` nothing needs."""
    counting = [each for each in changes if newer(each["version"]) > newer(old)]
    used: set[int] = set()
    bad, good = [], []
    for one in found:
        fits = [
            index
            for index, each in enumerate(counting)
            if fnmatchcase(one.case, each["cases"]) and fnmatchcase(one.clip, each["clips"])
        ]
        used.update(fits)
        (good if fits else bad).append(one)
    return bad, good, [each for index, each in enumerate(counting) if index not in used]


def table(found: list[Difference]) -> list[str]:
    """One line for each case: of how many clips, and the first ones."""
    lines = ["| Operation | Recordings | What is different |", "|---|---:|---|"]
    for case, group in itertools.groupby(
        sorted(found, key=lambda each: (each.case, each.clip)), lambda each: each.case
    ):
        each = list(group)
        first = "<br>".join(f"{one.clip}: {one.what}".replace("|", "\\|") for one in each[:KEPT_CLIPS])
        lines.append(f"| {case} | {len(each)} | {first} |")
    return lines


def report(bad: list[Difference], good: list[Difference], idle: list[dict[str, Any]], tag: str, compared: int) -> str:
    lines = [f"### Sounds and graphs beside {tag}: {len(bad)} of {compared} differ and nobody approved it", ""]
    if bad:
        lines += [*table(bad), ""]
    if idle:
        lines += ["Approved in tests/diff/changes.toml, but nothing is different:", ""]
        lines += [f"- {each['cases']} on {each['clips']}: {each['why']}" for each in idle] + [""]
    if good:
        lines += [f"Approved by the owner: {len(good)}", "", *table(good), ""]
    return "\n".join(lines) + "\n"


def requests_of(addon: Path, clips: dict[str, Path], folders: Path, lengths: dict[str, int]) -> Requests:
    asked = {name: [str(path), str(folders / name), lengths[name]] for name, path in clips.items()}
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "requests_of.py"), str(addon)],
        input=json.dumps(asked),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if done.returncode:
        raise SystemExit(f"{addon} could not say what it asks for:\n{done.stderr[-2000:]}")
    found: Requests = json.loads(done.stdout)
    return found


def compare(
    old: Requests, new: Requests, ask_old: Callable[..., Any], ask_new: Callable[..., Any], folders: Path, ffmpeg: Path
) -> tuple[list[Difference], int]:
    """Every difference, and how many were compared. The files are deleted at once: they are gigabytes."""
    kept: dict[str, int] = {}
    lock = threading.Lock()

    def one(clip: str, case: str) -> Difference | None:
        if case not in old[clip]:
            return Difference(case, clip, "new: the last release does not have it")
        if case not in new[clip]:
            return Difference(case, clip, "gone: the last release has it")
        before, now = ask_old(*old[clip][case]), ask_new(*new[clip][case])
        files = [Path(reply["ok"]["output"]) for reply in (before, now) if "output" in reply.get("ok", {})]
        try:
            what = ""
            if len(files) == 2:
                what = heard(files[0], files[1], ffmpeg)
            one, other = told(before, folders / "old"), told(now, folders / "new")
            if one != other:
                what = "; ".join(filter(None, [what, _first_difference(one, other)]))
            if what:
                with lock:
                    kept[case] = kept.get(case, 0) + 1
                    keep = kept[case] <= KEPT_CLIPS
                if keep:
                    (KEPT / case).mkdir(parents=True, exist_ok=True)
                    for file, which in zip(files, ("old", "new"), strict=False):
                        shutil.copyfile(file, KEPT / case / f"{Path(clip).name}.{which}{file.suffix}")
            return Difference(case, clip, what) if what else None
        finally:
            for file in files:
                file.unlink(missing_ok=True)

    todo = [(clip, case) for clip in new for case in sorted(old[clip].keys() | new[clip].keys())]
    with ThreadPoolExecutor(3) as pool:
        return [each for each in pool.map(lambda both: one(*both), todo) if each], len(todo)


def main(target: str, tag: str = "", clips_like: str = "*", cases_like: str = "*") -> int:
    from preflight import published

    sys.path.insert(0, str(ROOT))
    from tests.corpus.build import build

    package, pack = published(target, tag)
    version = package.stem.rpartition("-")[2]
    shutil.rmtree(KEPT, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="snappy-diff-") as place:
        folder = Path(place)
        with zipfile.ZipFile(package) as files:
            files.extractall(folder / "addon" / "snappy_audio_editor")
        with zipfile.ZipFile(pack) as files:
            files.extractall(folder / "engine")
        program = next((folder / "engine").rglob(f"snappy-engine{EXE}"))
        program.chmod(0o755)
        ffmpeg = next(ROOT.glob(f"engine/third_party/build/*/prefix/bin/ffmpeg{EXE}"))
        clips = {name: path for name, path in build(folder / "clips", ffmpeg).items() if fnmatchcase(name, clips_like)}
        for name, which in itertools.product(clips, ("old", "new")):
            (folder / which / name).mkdir(parents=True)
        engines = Engine([str(program)]), Engine([str(ROOT / "engine" / "target" / "release" / f"snappy-engine{EXE}")])
        try:
            probes = {name: engines[1].ask("probe", {"path": str(path)}) for name, path in clips.items()}
            lengths = {name: probe.get("ok", {}).get("duration_ms", 0) for name, probe in probes.items()}
            addons = folder / "addon" / "snappy_audio_editor", ROOT / "addon" / "snappy_audio_editor"
            old, new = (
                {
                    clip: {case: asked for case, asked in cases.items() if fnmatchcase(case, cases_like)}
                    for clip, cases in requests_of(addon, clips, folder / which, lengths).items()
                }
                for addon, which in zip(addons, ("old", "new"), strict=True)
            )
            found, compared = compare(old, new, engines[0].ask, engines[1].ask, folder, ffmpeg)
        finally:
            for engine in engines:
                engine.stop()
    changes = tomllib.loads(CHANGES.read_text(encoding="utf-8")).get("change", [])
    bad, good, idle = judge(found, changes, version)
    if tag or (clips_like, cases_like) != ("*", "*"):
        idle = []  # a change may have been taken back since; and a part says nothing about the rest
    text = report(bad, good, idle, version, compared)
    print(text)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text)
    if bad:
        print(f"the first {KEPT_CLIPS} of each, old and new: {KEPT.relative_to(ROOT)}")
    return 1 if bad or idle else 0
