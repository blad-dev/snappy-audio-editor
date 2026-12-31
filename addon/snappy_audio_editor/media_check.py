"""Anki's Tools, Check Media offers to delete every file that no note uses, and so the original of each edited sound.
That and the last versions are taken off its list, and the report says so (SPEC C72)."""

from __future__ import annotations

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


def keep_for_undo(output: Any) -> None:
    """``output``: what Check Media has found, before Anki shows it. Delete Unused deletes what ``unused`` has then."""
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
    names = {normalize("NFC", name) for name in kept}
    rest = [name for name in output.unused if normalize("NFC", name) not in names]
    if held := len(output.unused) - len(rest):
        del output.unused[:]
        output.unused.extend(rest)
        said = tr("Snappy Audio Editor keeps {0} of the unused files for Undo: originals and last versions.", held)
        output.report = f"{said}\n\n{output.report}"
