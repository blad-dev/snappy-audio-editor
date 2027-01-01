"""Which sound files are still needed though the note at hand has let go of them: by an open editor, whose note Anki may
not have stored or added yet, and by the history, for Undo. The trash and Check Media ask here (SPEC C18, C33, C72)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from html import unescape
from pathlib import Path
from typing import Any
from unicodedata import normalize

from aqt import mw

from . import runtime
from .persistent_undo import kept_versions
from .sound_refs import supported_sound_references

AT_ONCE = 500  # notes in one question to Anki's database
ALL = 1_000_000  # versions


class Opened:
    """What the open editors have at this moment; on the main thread."""

    def __init__(self) -> None:
        from .editor_session import SESSIONS

        self.now: set[str] = set()  # shown or recorded
        self.before: set[str] = set()  # for the Undo and Redo of what was edited since the note is shown
        self.texts: dict[int, list[str]] = {}  # the fields by the note's id
        for editor, session in list(SESSIONS.items()):
            if editor.note is None or editor.web is None:
                continue  # it has let go of its note, or its window has closed
            self.now |= session.recorded
            for fs in (fs for each in session.fields.values() for fs in each):
                self.now.add(fs.current_filename)
                self.before.add(fs.base_filename)
                self.before |= {name for old in (*fs.undo, *fs.redo) for name in (old.base_filename, old.filename)}
            self.texts.setdefault(editor.note.id, []).extend(editor.note.fields)

    def shown(self) -> set[str]:
        return named(self.now) | in_texts(text for each in self.texts.values() for text in each)


class Needed:
    """What the trash leaves alone. Made on the main thread; ``among`` runs on another one, for it waits."""

    def __init__(self, but: int) -> None:
        self._opened = Opened()
        self._open = self._opened.shown() | named(self._opened.before)
        self._history = runtime.persistent_undo()
        self._but = but  # the note that has let go of the file: Anki may not have stored that yet

    def among(self, col: Any, names: list[str]) -> set[str]:
        """Those of ``names`` that a note, an open editor or Undo needs."""
        edits = self._history.edits(Path(col.media.dir()))
        if edits is None:  # nobody knows what Undo needs: Check Media can still find the files later
            return set(names)
        kept = self._open | for_undo(col, edits, self._opened, named(names))
        return {
            name
            for name in names
            if normalize("NFC", name) in kept or any(note != self._but for note in col.find_notes(f'"{name}"'))
        }


def named(names: Iterable[str]) -> set[str]:
    """As names are compared: a Mac's may be written in another way."""
    return {normalize("NFC", name) for name in names}


def in_texts(texts: Iterable[str]) -> set[str]:
    """The files that fields name. By Anki's patterns, for sounds, pictures and more; its files_in_str makes LaTeX's
    pictures, too."""
    assert mw is not None and mw.col is not None
    found = {match["fname"] for text in texts for each in mw.col.media.regexps for match in re.finditer(each, text)}
    return named(found | set(map(unescape, found)))


def for_undo(
    col: Any, edits: dict[int, list[tuple[str, str]]], opened: Opened, names: set[str], last: int = ALL
) -> set[str]:
    """What Undo needs in the notes in which one of ``names`` was edited, by the history's ``edits``: the file each
    sound there began as, and its ``last`` versions."""
    notes = [note for note, each in edits.items() if any(normalize("NFC", old) in names for old, _new in each)]
    texts = {note: list(opened.texts.get(note, ())) for note in notes}
    for at in range(0, len(notes), AT_ONCE):
        ids = ",".join(map(str, notes[at : at + AT_ONCE]))
        for note, fields in col.db.all(f"select id, flds from notes where id in ({ids})"):
            texts[note].append(fields)
    kept: set[str] = set()
    for note, each in texts.items():
        shown = {reference.filename for text in each for reference in supported_sound_references(text)}
        kept |= kept_versions(edits[note], shown, last)
    return named(kept)
