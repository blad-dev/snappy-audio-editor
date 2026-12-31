"""A process's own memory on each system: what it has for itself, shared libraries excluded.

No system asks for a password or a package for that. The numbers of two systems are not the same thing: a Mac counts a
large block of a page twice (50 MB were 100, 2026-12-31). So compare them on one system only."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

LINUX = sys.platform == "linux"


def own_kb(pid: int) -> int:
    if sys.platform == "win32":
        return _windows_kb(pid)
    if sys.platform == "darwin":
        usage = (ctypes.c_uint64 * 64)()  # struct rusage_info_v4: a uuid of 16 bytes, then the numbers
        if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 4, ctypes.byref(usage)):
            return 0  # it has ended
        return usage[2 + 7] // 1024  # ri_phys_footprint, "Memory" in the Activity Monitor
    try:
        rows = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    except OSError:
        return 0
    return sum(int(row.split()[1]) for row in rows if row.startswith(("Private_Clean:", "Private_Dirty:")))


def _windows_kb(pid: int) -> int:
    class Counters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = (
            ("size", ctypes.c_ulong),
            ("faults", ctypes.c_ulong),
            ("others", ctypes.c_size_t * 8),
            ("private", ctypes.c_size_t),
        )

    kernel = ctypes.WinDLL("kernel32")  # pyright: ignore[reportAttributeAccessIssue]
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0
    found = Counters(size=ctypes.sizeof(Counters))
    told = kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(found), found.size)
    kernel.CloseHandle(handle)
    return found.private // 1024 if told else 0


def _processes() -> list[tuple[int, int, str]]:
    """Of each process its number, its parent's and its name."""
    if sys.platform == "win32":
        ask = 'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId) $($_.Name)" }'
        command = ["powershell", "-NoProfile", "-Command", ask]
    else:
        command = ["ps", "-A", "-o", "pid=,ppid=,comm="]
    told = subprocess.run(
        command, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace"
    ).stdout
    rows = [line.split(None, 2) for line in told.splitlines()]
    return [(int(row[0]), int(row[1]), row[2]) for row in rows if len(row) == 3]


def with_pages_kb() -> int:
    """This process and every QtWebEngineProcess below it (renderers, GPU, utility)."""
    children: dict[int, list[tuple[int, str]]] = {}
    for pid, parent, name in _processes():
        children.setdefault(parent, []).append((pid, name))
    total, stack = own_kb(os.getpid()), list(children.get(os.getpid(), []))
    while stack:
        pid, name = stack.pop()
        stack.extend(children.get(pid, []))
        if "QtWebEngine" in name:
            total += own_kb(pid)
    return total
