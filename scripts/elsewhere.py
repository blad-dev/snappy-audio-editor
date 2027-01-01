"""Does the Linux engine work on other systems than the one that tests it? `dev.py elsewhere`.

The same release engine makes the edits and graphs of scripts/requests_of.py twice: here, and in a container of another
distribution (`--image fedora:latest`, with nothing of ours but the program itself), or on an older processor
(`--cpu Nehalem`, of 2008, without AVX; QEMU ends a program that uses what that one does not have). It must start, and
answer everything as it does here. Another C library or processor rounds differently: that is told, but no fault, as
long as nobody can hear it.

No network, and of this computer only the folder with the clips."""

from __future__ import annotations

import itertools
import os
import re
import shutil
import sys
import tempfile
import time
from fnmatch import fnmatchcase
from pathlib import Path

import differences

ROOT = differences.ROOT
CLIPS = ("speech.ogg", "noisy.wav", "card.m4a", "44k_stereo_96k.mp3")
# A simulated processor is about twenty times slower: each part of the engine once.
SLOW_CLIPS = ("speech.ogg",)
SLOW_CASES = ("convert_*", "faster_mp3", "pauses_*_normal", "declick_*", "denoise_*_only", "dereverb_*_only", "hum_*")
INAUDIBLE_DB = -50  # what differs, below the sound itself
WORKERS = {"SNAPPY_BACKGROUND_WORKERS": "2"}


def in_container(image: str, folder: Path, program: Path) -> list[str]:
    if sys.platform == "win32":
        raise SystemExit("Linux containers are started from Linux.")
    user = f"{os.getuid()}:{os.getgid()}"
    room = ["--volume", f"{folder}:{folder}", "--volume", f"{program}:/snappy-engine:ro"]
    told = [part for name, value in WORKERS.items() for part in ("--env", f"{name}={value}")]
    return ["docker", "run", "--rm", "-i", "--network", "none", "--user", user, *room, *told, image, "/snappy-engine"]


def on_processor(cpu: str, program: Path) -> list[str]:
    return ["qemu-x86_64", "-cpu", cpu, str(program)]


def is_fault(what: str) -> bool:
    """Of a difference as scripts/differences.py words it: more than another rounding?"""
    return any(_is_fault(part) for part in what.split("; "))


def _is_fault(what: str) -> bool:
    heard = re.match(r"what differs is at (-?[\d.]+|-inf|nan) dB, ([+-]\d+) ms, ([+-][\d.]+) dB loud", what)
    if heard:
        apart, longer, louder = (float(each) for each in heard.groups())
        return not (apart <= INAUDIBLE_DB and longer == 0 and abs(louder) < 0.1)
    return not what.startswith("the same sound in another file") and not _nearly(what)


def _nearly(what: str) -> bool:
    """Numbers of an answer that differ only by rounding, as `peak: 0.51234 → 0.51235`."""
    numbers = re.search(r"(-?\d+(?:\.\d+)?(?:e-?\d+)?) → (-?\d+(?:\.\d+)?(?:e-?\d+)?)$", what)
    if not numbers:
        return False
    here, there = float(numbers[1]), float(numbers[2])
    return abs(here - there) <= 0.001 * max(1.0, abs(here))


def main(image: str, cpu: str) -> int:
    sys.path.insert(0, str(ROOT))
    from tests.corpus.build import build

    where = image or f"processor {cpu}"
    program = ROOT / "engine" / "target" / "release" / "snappy-engine"
    ffmpeg = next(ROOT.glob("engine/third_party/build/*/prefix/bin/ffmpeg")).resolve()
    wanted, cases = (SLOW_CLIPS, SLOW_CASES) if cpu else (CLIPS, ("*",))
    began = time.monotonic()
    shutil.rmtree(differences.KEPT, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="snappy-elsewhere-") as place:
        folder = Path(place)
        alone = folder / "snappy-engine"  # a container gets this file, not what a link leads to
        shutil.copy2(program, alone)
        clips = {name: path for name, path in build(folder / "clips", ffmpeg).items() if name in wanted}
        for name, which in itertools.product(clips, ("old", "new")):
            (folder / which / name).mkdir(parents=True)
        command = in_container(image, folder, alone) if image else on_processor(cpu, alone)
        engines = differences.Engine([str(alone)]), differences.Engine(command)
        try:
            asked = {name: {"path": str(path)} for name, path in clips.items()}
            probes = [{name: each.ask("probe", params) for name, params in asked.items()} for each in engines]
            if bad := [f"{name}: {answer}" for name, answer in probes[1].items() if "ok" not in answer]:
                print(f"{where}: the engine does not work", *bad, sep="\n")
                return 1
            lengths = {name: probe["ok"]["duration_ms"] for name, probe in probes[0].items()}
            addon = ROOT / "addon" / "snappy_audio_editor"
            old, new = (differences.requests_of(addon, clips, folder / which, lengths) for which in ("old", "new"))
            for requests, clip in itertools.product((old, new), clips):
                requests[clip] = {
                    case: what
                    for case, what in requests[clip].items()
                    if any(fnmatchcase(case, like) for like in cases)
                }
            found, compared = differences.compare(old, new, engines[0].ask, engines[1].ask, folder, ffmpeg)
        except BrokenPipeError:
            print(f"{where}: the engine ended. What it said is above.")
            return 1
        finally:
            for engine in engines:
                engine.stop()
    faults = [each for each in found if is_fault(each.what)]
    lines = [f"## {where}", "", f"{compared} compared in {time.monotonic() - began:.0f} s, {len(faults)} wrong", ""]
    lines += [f"{len(found) - len(faults)} are rounded differently, which nobody can hear", ""]
    lines += differences.table(faults or found)
    text = "\n".join(lines) + "\n"
    print(text)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text)
    return 1 if faults or not compared else 0
