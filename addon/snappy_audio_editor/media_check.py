"""Anki's Tools, Check Media offers to delete every file that no note uses, and so the original of each edited sound.
That and the last versions are taken off its list, and the report says so (SPEC C72). So is what is in use by now: the
check reads the notes at one moment, and an edit may be stored only after that."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from unicodedata import normalize

from aqt import mw

from . import runtime
from .l10n import tr
from .needed_files import Opened, for_undo, in_texts, named
from .settings import settings_config

LATE_S = 5  # a note's change is stored by then: Anki's page waits 0.6 s
_began = float("-inf")


def check_begins() -> None:
    global _began
    _began = time.time()


def keep(output: Any) -> None:
    """``output``: what Check Media has found, before Anki shows it. Delete Unused deletes what ``unused`` has then."""
    if output.unused:
        opened = Opened()
        _take_off(output, _in_use(output.unused, opened))
        _keep_for_undo(output, opened)


def _take_off(output: Any, names: set[str]) -> int:
    rest = [name for name in output.unused if normalize("NFC", name) not in names]
    if held := len(output.unused) - len(rest):
        del output.unused[:]
        output.unused.extend(rest)
    return held


def _in_use(unused: list[str], opened: Opened) -> set[str]:
    """What the check could not know of: the files that open editors have, those of notes changed since it began, and
    ours that have come since, whose notes are written next."""
    assert mw is not None and mw.col is not None and mw.col.db is not None
    since = max(_began, time.time() - 3600)  # an hour, should somebody else have begun the check
    fresh: set[str] = set()
    for name in unused:
        if "_aqe_" in name:
            try:
                if Path(mw.col.media.dir(), name).stat().st_mtime >= since:
                    fresh.add(name)
            except OSError:
                continue
    changed = mw.col.db.list("select flds from notes where mod >= ?", int(since) - LATE_S)
    return named(fresh) | in_texts(changed) | opened.shown()


def _keep_for_undo(output: Any, opened: Opened) -> None:
    config = settings_config(runtime.config())
    if not config["check_media_keeps_originals"] or not output.unused:
        return
    assert mw is not None and mw.col is not None
    edits = runtime.persistent_undo().edits(Path(mw.col.media.dir()))
    if edits is None:
        said = tr("Snappy Audio Editor could not read its history: deleting the unused files can delete originals.")
        output.report = f"{said}\n\n{output.report}"
        return
    kept = for_undo(mw.col, edits, opened, named(output.unused), config["check_media_keeps_versions"])
    if held := _take_off(output, kept):
        said = tr("Snappy Audio Editor keeps {0} of the unused files for Undo: originals and last versions.", held)
        output.report = f"{said}\n\n{output.report}"
