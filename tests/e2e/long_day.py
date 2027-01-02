"""What a long working day leaves behind (test_long_day.py): what this Anki holds now, and whether that grows.

It is looked at with no editor open, so each look should find the same. Linux only: the numbers come from /proc."""

from __future__ import annotations

import gc
import os
import statistics
import threading
from collections import Counter
from collections.abc import Iterable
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


def sound_outputs() -> Counter[str]:
    """Whose page has each sound output that Anki holds: a piece of shared memory that both have."""
    from PyQt6.QtWebEngineCore import QWebEnginePage

    held = {}
    for link in Path("/proc/self/fd").iterdir():
        with suppress(OSError):
            if os.readlink(link).startswith("/dev/shm/") and link.stat().st_size in (2096, 4144, 8240):
                held[link.stat().st_ino] = link.stat().st_size
    names: dict[int, list[str]] = {}
    for each in gc.get_objects():
        if isinstance(each, QWebEnginePage):
            with suppress(RuntimeError):
                owner = type(each.parent()).__name__ if each.parent() else "-"
                names.setdefault(each.renderProcessPid(), []).append(f"{owner}:{each.title() or each.url().path()}"[:60])
    found: Counter[str] = Counter()
    seen = set()
    for pid, name in below(os.getpid()).items():
        if "QtWebEngine" not in name:
            continue
        inodes = set()
        with suppress(OSError):
            for line in Path(f"/proc/{pid}/maps").read_text().splitlines():
                inodes.add(int(line.split()[4]))
        with suppress(OSError):
            for link in Path(f"/proc/{pid}/fd").iterdir():
                with suppress(OSError):
                    inodes.add(link.stat().st_ino)
        for inode in held.keys() & inodes:
            seen.add(inode)
            found[f"sound output of {pid} {names.get(pid, 'no page')}"] += 1
    found["sound output of nobody"] = len(held.keys() - seen)
    return found


def objects(modules: Iterable[str]) -> Counter[str]:
    """The living objects of classes from these modules, by class."""
    wanted = tuple(modules)
    kinds = (type(each) for each in gc.get_objects())
    return Counter(
        f"{kind.__module__}.{kind.__qualname__}" for kind in kinds if str(kind.__module__).startswith(wanted)
    )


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
    return numbers, parts + memory + sound_outputs()
