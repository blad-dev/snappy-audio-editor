"""Files go to the trash of Anki's media. Windows moves no file that is open, and Anki's media server has one open for
as long as a page loads it: a file that cannot go at once is tried again a moment later.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from aqt import mw

if TYPE_CHECKING:
    from concurrent.futures import Future

    from .needed_files import Needed

PAUSES_MS = (200, 500, 1000, 2000, 4000)
STORED_MS = 1000  # after the pauses up to this one, Anki has stored the note: its page waits 600 ms
logger = logging.getLogger(__name__)


class _Attempt(NamedTuple):
    moved: int
    held: list[str]
    error: Exception | None


def _attempt(col: Any, names: list[str], needed: Needed | None) -> _Attempt:
    from anki.errors import BackendIOError

    moved, held, error = 0, [], None
    folder = Path(col.media.dir())
    kept = needed.among(col, names) if needed is not None else set()
    for name in names:  # one by one: Anki leaves out all that follow a missing one
        if name in kept or not (folder / name).exists():
            continue
        try:
            col.media.trash_files([name])
            moved += 1
        except BackendIOError as failure:
            held.append(name)
            error = error or failure
    return _Attempt(moved, held, error)


def _log(error: Exception) -> None:
    logger.warning("not moved to the trash of Anki's media: %s", error)


def move(
    names: Iterable[str],
    *,
    used_stay: bool = False,
    but: int = 0,
    done: Callable[[int], object] = lambda _count: None,
    failed: Callable[[Exception], object] = _log,
) -> None:
    """Move the files ``names``, then tell ``done`` how many, or ``failed`` why one is still there. ``used_stay``: not
    those that a note, an open editor or Undo needs, but the note ``but`` does not count: it has let go of them, which
    Anki may not have stored yet. One that is tried again stays in any case if it is needed by then."""
    pauses = iter(PAUSES_MS)
    moved = 0
    of = mw.col if mw is not None else None

    def attempt(left: list[str], used_stay: bool, but: int = 0) -> None:
        if mw is None or mw.col is None or mw.col is not of:  # Anki closes, or has another profile by now
            return
        col = mw.col
        needed = None
        if used_stay:
            from .needed_files import Needed

            needed = Needed(but)
        mw.taskman.run_in_background(lambda: _attempt(col, left, needed), over)

    def over(future: Future[_Attempt]) -> None:
        nonlocal moved
        try:
            result = future.result()
        except Exception as error:
            failed(error)
            return
        moved += result.moved
        if result.error is None:
            done(moved)
        elif mw is not None and (pause := next(pauses, None)) is not None:
            left_by = but if pause < STORED_MS else 0
            mw.progress.single_shot(pause, lambda: attempt(result.held, True, left_by))
        else:
            failed(result.error)

    attempt(list(names), used_stay, but)
