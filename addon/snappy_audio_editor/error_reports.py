"""Unexpected errors of ours since Anki started: which of them the user is told of, and what a report says (SPEC C75).

Pure Python, no Anki imports. Nothing here sends anything."""

from __future__ import annotations

import errno
import logging
import re
import time
import traceback
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from .contracts import ERROR_WINDOW_VALUES
from .support_report import without_user_name

KEY = "error_window"
DEFAULT = "few"
MOST = 3  # windows in one session of Anki, unless the user wants every one
GAP_S = 60.0  # between two windows, always: errors that come by the hundred must not bury Anki under windows
KEPT = 50  # different errors; what comes after them is only counted
NEW_ISSUE = "https://github.com/blad-dev/snappy-audio-editor/issues/new"
LONGEST_URL = 7000  # browsers and GitHub take about 8,000 letters
# The computer's troubles, not our mistakes. What failed has said so where the user worked.
_THEIRS = {errno.ENOSPC, errno.EDQUOT, errno.EACCES, errno.EPERM, errno.EROFS, errno.EIO}


@dataclass
class Heard:
    title: str
    text: str
    time: str
    count: int = 1
    told: bool = False


def error_window(value: object) -> str:
    return value if isinstance(value, str) and value in ERROR_WINDOW_VALUES else DEFAULT


class ErrorReports:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.errors: dict[str, Heard] = {}
        self.others = 0  # different ones beyond the first KEPT
        self.windows = 0
        self.open = False
        self._clock = clock
        self._last: float | None = None

    def hear(self, record: logging.LogRecord) -> None:
        """An error that was logged; the same one is only counted."""
        key, title, quiet = _signature(record)
        known = self.errors.get(key)
        if known is not None:
            known.count += 1
        elif len(self.errors) >= KEPT:
            self.others += 1
        else:
            when = time.strftime("%H:%M:%S", time.localtime(record.created))
            self.errors[key] = Heard(title, logging.Formatter().format(record), when, told=quiet)

    def wait(self, mode: str) -> float | None:
        """In how many seconds a window may tell of what is new; None: it may not."""
        if self.open or mode == "never" or all(each.told for each in self.errors.values()):
            return None
        if mode != "every" and self.windows >= MOST:
            return None
        return 0.0 if self._last is None else max(0.0, self._last + GAP_S - self._clock())

    def opened(self, *, by_itself: bool) -> None:
        self.open = True
        if by_itself:
            self.windows += 1
            self._last = self._clock()
        for each in self.errors.values():
            each.told = True

    def closed(self) -> None:
        self.open = False


def _signature(record: logging.LogRecord) -> tuple[str, str, bool]:
    """What makes an error the same one again, its name, and whether no window opens because of it: Anki shows its own
    for what nobody caught."""
    error = record.exc_info[1] if record.exc_info else None
    if error is None:
        said = record.getMessage()
        return re.sub(r"\d{5,}", "", said), said.splitlines()[0][:100], False
    frames = [f"{PurePath(frame.filename).name}:{frame.lineno}" for frame in traceback.extract_tb(error.__traceback__)]
    kind, place = type(error).__name__, frames[-1] if frames else "?"
    theirs = isinstance(error, OSError) and error.errno in _THEIRS
    return " ".join([kind, *frames]), f"{kind} in {place}", theirs or record.msg == "uncaught"


def report(
    reports: ErrorReports, about: Sequence[str], events: Sequence[str], home: PurePath, profile: str = ""
) -> tuple[str, str]:
    """The whole text of a report, short enough for the address of a new issue, and that address."""
    errors = sorted(reports.errors.values(), key=lambda each: each.time, reverse=True)
    title = errors[0].title if errors else "An error"
    texts = [f"{each.time}{f', {each.count} times' if each.count > 1 else ''}: {each.text}" for each in errors]
    if reports.others:
        texts.append(f"and {reports.others} other errors")
    before = list(events)
    limit = 100
    while True:
        said = [*about, "", *texts, *(["", "Before that:", *before] if before else [])]
        text = without_user_name("\n".join(said), home, profile)
        url = _address(without_user_name(title, home, profile), "; ".join(about), text)
        if len(url) <= LONGEST_URL or limit <= 2:
            return text, url
        if before:
            before = before[1 + len(before) // 3 :]
        else:
            limit = limit * 2 // 3
            texts = [_shorter(each, limit) for each in texts[: max(1, limit // 5)]]


def _shorter(text: str, lines: int) -> str:
    """The end says most: the error itself, and where it was."""
    rows = [row if len(row) <= 300 else f"{row[:200]} […] {row[-90:]}" for row in text.splitlines()]
    return "\n".join(rows if len(rows) <= lines else [rows[0], "[…]", *rows[-max(1, lines - 2) :]])


def _address(title: str, versions: str, text: str) -> str:
    fields = {"template": "problem.yml", "title": title, "versions": versions, "report": f"```text\n{text}\n```"}
    return f"{NEW_ISSUE}?{urllib.parse.urlencode(fields)}"
