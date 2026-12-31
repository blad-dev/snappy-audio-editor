"""The heavy commands of dev.py leave the computer usable, and say how much memory they needed.

On Linux with systemd, such a command starts itself again inside a scope with a memory limit: what grows without end is
stopped by its own limit and not by freezing the computer. It also gets a smaller share of the processor, which counts
only while other programs want it, too. SNAPPY_AWAY=1 lifts that share while nobody works here; the memory limit always
stays. Each run's highest memory goes to e2e-artifacts/memory.txt, and one far above the earlier runs of the same
command is said aloud: it may be a leak. Elsewhere, and on GitHub's machines, the commands run as they are.
"""

from __future__ import annotations

import os
import shutil
import statistics
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

RECORDS = Path(__file__).resolve().parents[1] / "e2e-artifacts" / "memory.txt"
INSIDE = "SNAPPY_LIMITED"  # set for what already runs in such a scope: its own commands belong to it
MB = 1 << 20


class Limit(NamedTuple):
    megabytes: int
    share: int = 20  # of the processor; an ordinary program has 100


ANKI = Limit(2000)  # one needs up to 1200, and four side by side leave room for who works here
LIMITS = {
    **dict.fromkeys(("test-e2e", "test-new", "test-one", "test-full-disk", "screenshots", "readme-pictures"), ANKI),
    "perf": Limit(2000, share=50),
    "speed": Limit(2000, share=50),
    **dict.fromkeys(("preflight", "check", "test", "diff", "fuzz", "mutants", "build"), Limit(6000)),
    **dict.fromkeys(
        ("build-ffmpeg", "build-praat", "build-rnnoise", "build-litert", "build-sherpa", "pack-engine"), Limit(6000)
    ),
}


def scope(command: str, env: Mapping[str, str], system: str = sys.platform) -> list[str]:
    """What to put before the command, or nothing where it runs as it is."""
    limit = LIMITS.get(command)
    if limit is None or system != "linux" or INSIDE in env or "CI" in env or not shutil.which("systemd-run"):
        return []
    settings = [f"MemoryMax={env.get('SNAPPY_MEMORY_MB') or limit.megabytes}M", "MemorySwapMax=0", "OOMPolicy=continue"]
    if env.get("SNAPPY_AWAY") != "1":
        settings.append(f"CPUWeight={limit.share}")
    return ["systemd-run", "--user", "--scope", "--quiet", *(f"--property={each}" for each in settings), "--"]


def _enter_as_root(megabytes: int) -> None:
    """GitHub's machines have no session of a user that could make a scope, but let us be root."""
    group = f"/sys/fs/cgroup/snappy-{os.getpid()}"
    steps = f"mkdir {group}; echo {megabytes}M >{group}/memory.max; echo 0 >{group}/memory.swap.max"
    subprocess.run(["sudo", "sh", "-ec", f"{steps}; echo {os.getpid()} >{group}/cgroup.procs"], check=True)
    os.environ[INSIDE] = "1"


def enter(command: str) -> None:
    """Start this very command again in its scope; returns where there is none."""
    if "CI" in os.environ and "SNAPPY_MEMORY_MB" in os.environ and INSIDE not in os.environ:
        return _enter_as_root(int(os.environ["SNAPPY_MEMORY_MB"]))
    before = scope(command, os.environ)
    if not before:
        return None
    if subprocess.run([*before, "true"], capture_output=True, check=False).returncode:
        print("This computer offers no memory limit (systemd-run): the command runs without one.", flush=True)
        return None
    os.environ[INSIDE] = "1"
    sys.stdout.flush()
    os.execvp(before[0], [*before, sys.executable, *sys.argv])


def used(group: Path) -> int:
    """Bytes that nothing but ending a program gives back; files kept for speed do not count."""
    parts = dict(line.split() for line in (group / "memory.stat").read_text().splitlines())
    return int(parts["anon"]) + int(parts["shmem"])


def stopped(group: Path) -> int:
    """How many programs the limit has ended."""
    events = dict(line.split() for line in (group / "memory.events").read_text().splitlines())
    return int(events["oom_kill"])


def unusual(records: str, name: str, megabytes: int) -> str:
    """Says so when a run needed far more than the earlier ones of the same command."""
    rows = [line.split("\t") for line in records.splitlines()]
    earlier = [int(row[1]) for row in rows if len(row) == 4 and row[3] == name][-10:]
    if len(earlier) < 3:
        return ""
    usual = round(statistics.median(earlier))
    if megabytes <= usual * 1.3 or megabytes - usual < 200:
        return ""
    return f"MORE MEMORY THAN USUAL: {megabytes} MB, before it was about {usual} MB. A leak?"


@contextmanager
def watched(
    name: str, group: Path | None = None, records: Path = RECORDS, clock: Callable[[], float] = time.monotonic
) -> Iterator[None]:
    """Measures the scope we run in, and reports at the end, also when the command fails."""
    if group is None:
        if os.environ.get(INSIDE) != "1":
            yield  # no scope of our own, or a command within one
            return
        os.environ[INSIDE] = "within"
        group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::/")[1]
    began, highest, done = clock(), used(group), threading.Event()

    def watch() -> None:
        nonlocal highest
        while not done.wait(0.5):
            highest = max(highest, used(group))

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join()
        megabytes = max(highest, used(group)) // MB
        most = int((group / "memory.max").read_text()) // MB
        if killed := stopped(group):  # says nothing about the usual need, so it is not kept
            told = [f"THE MEMORY LIMIT OF {most} MB WAS REACHED and ended {killed} program(s): see the failures above."]
        else:
            told = [f"Memory: at most {megabytes} MB of {most} allowed."]
            told.append(unusual(records.read_text() if records.exists() else "", name, megabytes))
            records.parent.mkdir(exist_ok=True)
            with records.open("a") as out:
                out.write(f"{time.strftime('%Y-%m-%d %H:%M')}\t{megabytes}\t{clock() - began:.0f} s\t{name}\n")
        print("\n".join(filter(None, told)), flush=True)
