"""What a long working day leaves behind (test_long_day.py): what this Anki holds now, and whether that grows.

It is looked at with no editor open, so each look should find the same. Linux only: the numbers come from /proc."""

from __future__ import annotations

import gc
import os
import statistics
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from contextlib import suppress
from pathlib import Path

WARM = 0.2  # of the looks, at the beginning: caches fill, Chromium starts what it needs once


def usual(values: list[float]) -> tuple[float, float]:
    """The median of the first third, once warm, and of the last. Up and down does not count, nor one odd look."""
    warm = values[int(len(values) * WARM) :]
    third = max(1, len(warm) // 3)
    return statistics.median(warm[:third]), statistics.median(warm[-third:])


def growth(values: list[float]) -> float:
    first, last = usual(values)
    return last - first


def own_memory_mb(pid: int | str) -> float:
    """What the process would free at its end: shared libraries are left out."""
    lines = Path(f"/proc/{pid}/smaps_rollup").read_text(encoding="ascii").splitlines()
    return sum(int(line.split()[1]) for line in lines if line.startswith(("Private_Clean:", "Private_Dirty:"))) / 1024


def below(pid: int) -> dict[int, str]:
    """Every process this one has started, and theirs: number and name. One that has ended but waits is there, too."""
    children: dict[int, list[tuple[int, str]]] = {}
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            name, _, rest = (entry / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")
        except OSError:  # it ended just now
            continue
        children.setdefault(int(rest.split()[1]), []).append((int(entry.name), name.partition("(")[2]))
    found: dict[int, str] = {}
    waiting = [pid]
    while waiting:
        for child, name in children.get(waiting.pop(), []):
            found[child] = name
            waiting.append(child)
    return found


def open_files(pid: int | str) -> Counter[str]:
    """What it has open, by kind: a file's folder, or socket, pipe and the like."""
    kinds: Counter[str] = Counter()
    for link in Path(f"/proc/{pid}/fd").iterdir():
        try:
            target = os.readlink(link)
        except OSError:
            continue
        kind = str(Path(target).parent) if target.startswith("/") else target.partition(":")[0]
        if kind == "/dev/shm" or "memfd" in target:  # the size tells a page's sound from its pictures
            with suppress(OSError):
                kind += f", {link.stat().st_size} bytes"
        kinds[kind] += 1
    return kinds


SOUND_OUTPUT = (2096, 4144, 8240)  # bytes of shared memory, by the sound's rate (Chromium 140)


def orphans() -> set[int]:
    """Sound outputs that Anki still holds, and no page any more."""
    held = set()
    for link in Path("/proc/self/fd").iterdir():
        with suppress(OSError):
            if os.readlink(link).startswith("/dev/shm/") and (one := link.stat()).st_size in SOUND_OUTPUT:
                held.add(one.st_ino)
    for pid, name in below(os.getpid()).items() if held else ():
        if "QtWebEngine" in name:
            with suppress(OSError):
                held -= {int(line.split()[4]) for line in Path(f"/proc/{pid}/maps").read_text().splitlines()}
    return held


class Leftovers:
    """Which step left a sound output behind (2027-01-01: about one every four minutes, Q-sound). An output is without a
    page for a moment whenever one closes, so only those are told that are still there at the next look."""

    def __init__(self, now: Callable[[], set[int]] = orphans) -> None:
        self._now = now
        self._after: dict[int, str] = {}
        self._told: set[int] = set()

    def watch(self, after: Callable[[], str]) -> None:
        """After every step: ``after`` says what has been done. It is asked only when there is a new one."""
        now = self._now()
        self._after = {one: what for one, what in self._after.items() if one in now}
        for one in now - self._after.keys():
            self._after[one] = after()

    def tell(self) -> list[str]:
        """Those not told yet, once the closed windows are gone."""
        now = self._now()
        self._after = {one: what for one, what in self._after.items() if one in now}
        new = self._after.keys() - self._told
        self._told = set(self._after)
        return [f"SOUND OUTPUT LEFT {one}, {self._after[one]}" for one in sorted(new)]


def objects(modules: Iterable[str]) -> Counter[str]:
    """The living objects of classes from these modules, by class."""
    wanted = tuple(modules)
    kinds = (type(each) for each in gc.get_objects())
    return Counter(
        f"{kind.__module__}.{kind.__qualname__}" for kind in kinds if str(kind.__module__).startswith(wanted)
    )


def pages_collect_garbage(wait: Callable[[], None]) -> None:
    """Chromium frees what a page has dropped when it likes, here after hundreds of MB: that is no growth."""
    from PyQt6 import sip
    from PyQt6.QtWebEngineCore import QWebEnginePage

    pages = [each for each in gc.get_objects() if isinstance(each, QWebEnginePage) and not sip.isdeleted(each)]
    told: list[object] = []
    for page in pages:
        page.runJavaScript("typeof gc === 'function' && (gc(), gc(), true)", told.append)
    for _ in range(100):
        if len(told) == len(pages):
            break
        wait()
    assert told and all(each is True for each in told), f"of {len(pages)} pages: {told}; is --expose-gc set?"


def look(engine: int, addon: str) -> tuple[dict[str, float], Counter[str]]:
    """The numbers, and beside them what they are made of, for the report of a red one."""
    gc.collect()
    processes = below(os.getpid())
    pages = [pid for pid, name in processes.items() if "QtWebEngine" in name]
    memory: Counter[str] = Counter()
    for pid in pages:
        with suppress(OSError):  # it ended just now
            memory[f"MB of page process {pid}"] = round(own_memory_mb(pid))
    living = objects((addon, "aqt.editor", "aqt.webview"))
    ours, theirs = open_files("self"), open_files(engine)
    numbers = {
        "memory of Anki (MB)": own_memory_mb("self"),
        "memory of its pages (MB)": memory.total(),
        "memory of the engine (MB)": own_memory_mb(engine),
        "open files of Anki": ours.total(),
        "open files of the engine": theirs.total(),
        "threads of Anki": len(list(Path("/proc/self/task").iterdir())),
        "threads of Python": threading.active_count(),
        "threads of the engine": len(list(Path(f"/proc/{engine}/task").iterdir())),
        "processes": len(processes),
        "objects of the add-on": sum(count for name, count in living.items() if name.startswith(addon)),
        "editors and pages": sum(count for name, count in living.items() if not name.startswith(addon)),
    }
    parts = living + Counter({f"open: {name}": count for name, count in ours.items()})
    parts += Counter({f"engine, open: {name}": count for name, count in theirs.items()})
    parts += Counter(f"process: {name}" for name in processes.values())
    parts += Counter(f"thread: {thread.name}" for thread in threading.enumerate())
    return numbers, parts + memory
