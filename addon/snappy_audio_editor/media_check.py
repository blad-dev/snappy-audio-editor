"""Anki's Tools, Check Media offers to delete every file that no note uses, and so the original of each edited sound.
That and the last versions are taken off its list, and the report says so (SPEC C72). So is what is in use by now: the
check reads the notes at one moment, and an edit may be stored only after that."""

from __future__ import annotations

import re
import time
from html import unescape
from pathlib import Path
from typing import Any
from unicodedata import normalize

from aqt import mw

from . import runtime
from .l10n import tr
from .persistent_undo import kept_versions
from .settings import settings_config
from .sound_refs import supported_sound_references

AT_ONCE = 500  # notes asked for in one question


LATE_S = 5  # a note's change is stored by then: Anki's page waits 0.6 s
_began = float("-inf")


def check_begins() -> None:
    global _began
    _began = time.time()


def keep(output: Any) -> None:
    """``output``: what Check Media has found, before Anki shows it. Delete Unused deletes what ``unused`` has then."""
    if output.unused:
        _take_off(output, _in_use(output.unused))
        _keep_for_undo(output)


def _take_off(output: Any, names: set[str]) -> int:
    rest = [name for name in output.unused if normalize("NFC", name) not in names]
    if held := len(output.unused) - len(rest):
        del output.unused[:]
        output.unused.extend(rest)
    return held


def _in_use(unused: list[str]) -> set[str]:
    """What the check could not know of: the files of the notes in open editors, of notes changed since it began, and
    ours that have come since, whose notes are written next."""
    from .editor_session import SESSIONS

    assert mw is not None and mw.col is not None and mw.col.db is not None
    media = mw.col.media
    since = max(_began, time.time() - 3600)  # an hour, should somebody else have begun the check
    names: set[str] = set()
    texts = mw.col.db.list("select flds from notes where mod >= ?", int(since) - LATE_S)
    for editor, session in list(SESSIONS.items()):
        if editor.note is None or editor.web is None:
            continue  # it has let go of its note, or its window has closed
        names |= session.recorded
        names |= {fs.current_filename for each in session.fields.values() for fs in each}
        texts += editor.note.fields
    for text in texts:
        for pattern in media.regexps:  # Anki's, for sounds, pictures and more; its files_in_str makes LaTeX's, too
            for found in re.finditer(pattern, text):
                names |= {found["fname"], unescape(found["fname"])}
    for name in unused:
        if "_aqe_" in name:
            try:
                fresh = Path(media.dir(), name).stat().st_mtime >= since
            except OSError:
                continue
            if fresh:
                names.add(name)
    return {normalize("NFC", name) for name in names}


def _keep_for_undo(output: Any) -> None:
    config = settings_config(runtime.config())
    if not config["check_media_keeps_originals"] or not output.unused:
        return
    assert mw is not None and mw.col is not None and mw.col.db is not None
    edits = runtime.persistent_undo().edits(Path(mw.col.media.dir()))
    if edits is None:
        said = tr("Snappy Audio Editor could not read its history: deleting the unused files can delete originals.")
        output.report = f"{said}\n\n{output.report}"
        return
    unused = {normalize("NFC", name) for name in output.unused}
    notes = [note for note, each in edits.items() if any(normalize("NFC", old) in unused for old, _new in each)]
    kept: set[str] = set()
    for at in range(0, len(notes), AT_ONCE):
        ids = ",".join(map(str, notes[at : at + AT_ONCE]))
        for note, fields in mw.col.db.all(f"select id, flds from notes where id in ({ids})"):
            shown = [reference.filename for reference in supported_sound_references(fields)]
            kept |= kept_versions(edits[note], shown, config["check_media_keeps_versions"])
    if held := _take_off(output, {normalize("NFC", name) for name in kept}):
        said = tr("Snappy Audio Editor keeps {0} of the unused files for Undo: originals and last versions.", held)
        output.report = f"{said}\n\n{output.report}"
