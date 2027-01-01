"""Anki stores a note once and does not try again: on a full disk what the user did last is gone as soon as the editor
shows another note. So we hold what could not be stored, and store it once there is room (SPEC C74)."""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage
from typing import Any

from aqt import mw

from .jobs import ROOM

TRY_MS = 2000
SELDOM_MS = 60_000

State = tuple[int, tuple[str, ...], tuple[str, ...]]  # the note type, the fields and the tags


@dataclass
class Unstored:
    wanted: State
    seen: list[State]  # the note as Anki has it, and as its editor wanted it since: anything else is somebody else's


_unstored: dict[int, Unstored] = {}
_collection = ""  # they are of this one: another profile can have a note with the same id
_running = False
_wait_ms = TRY_MS


def being_stored(note: Any) -> None:
    """Anki stores ``note`` just now or in a moment, which fails on a full disk and nobody tells us."""
    if getattr(note, "id", 0) and (note.id in _of_this_collection() or not _room()):
        hold(note.id, _state(note))


def not_stored(request: bytes) -> None:
    """Anki's new editor asked for ``request``, which failed."""
    from anki.notes_pb2 import UpdateNotesRequest

    for note in UpdateNotesRequest.FromString(request).notes:
        hold(note.id, (note.notetype_id, tuple(note.fields), tuple(note.tags)))


def hold(note_id: int, wanted: State) -> None:
    from anki.errors import NotFoundError

    global _wait_ms
    assert mw is not None and mw.col is not None
    held = _of_this_collection().get(note_id)
    if held is None:
        try:
            held = Unstored(wanted, [_state(mw.col.get_note(note_id))])  # type: ignore[arg-type]
        except NotFoundError:
            return
        _unstored[note_id] = held
    held.wanted = wanted
    held.seen.append(wanted)
    _wait_ms = TRY_MS
    _later()


def on_stored() -> None:
    """Anki has changed notes. What it had of ours before that must not come back over the user's Undo."""
    from anki.errors import NotFoundError

    for note_id, held in list(_of_this_collection().items()):
        assert mw is not None and mw.col is not None
        try:
            there = _state(mw.col.get_note(note_id))  # type: ignore[arg-type]
        except NotFoundError:
            there = held.wanted
        if there == held.wanted:
            del _unstored[note_id]
        elif there in held.seen:
            while held.seen[0] != there or there in held.seen[1:]:
                del held.seen[0]


def close() -> None:
    """The profile closes: a last try. What there is no room for even now is lost, as without us."""
    if mw is None or mw.col is None or not _of_this_collection() or not _room():
        return
    for note_id, each in _unstored.items():
        with suppress(Exception):
            _store(mw.col, note_id, each.wanted, tuple(each.seen))


def _of_this_collection() -> dict[int, Unstored]:
    """A quit that the user cancels closes nothing, so ``close`` keeps them; the next profile must not get them."""
    global _collection
    assert mw is not None and mw.col is not None
    if _collection != mw.col.path:
        _collection = mw.col.path
        _unstored.clear()
    return _unstored


def _later() -> None:
    global _running
    if not _running:
        _running = True
        assert mw is not None
        mw.progress.single_shot(_wait_ms, _try, False)


def _try() -> None:
    global _running
    _running = False
    if mw is None or mw.col is None:  # the profile has closed
        _unstored.clear()
    if not _unstored or not _of_this_collection():
        return
    if not _room():
        _later()
        return
    from aqt.operations import CollectionOp

    note_id, held = next(iter(_unstored.items()))
    wanted, seen = held.wanted, tuple(held.seen)

    def stored(_changes: object) -> None:
        if held.wanted == wanted and _unstored.get(note_id) is held:  # nothing new since
            del _unstored[note_id]
        _later()

    def failed(_error: Exception) -> None:
        """Perhaps the room was gone again at once. Anki has told the user about the first time."""
        global _wait_ms
        if _unstored.get(note_id) is held:
            _unstored[note_id] = _unstored.pop(note_id)  # the others first
        _wait_ms = min(2 * _wait_ms, SELDOM_MS)
        _later()

    work = CollectionOp(mw, lambda col: _store(col, note_id, wanted, seen))
    work.success(stored).failure(failed).run_in_background(initiator=_editor_of(note_id))


def _store(col: Any, note_id: int, wanted: State, seen: tuple[State, ...]) -> Any:
    """In the collection's own thread, after all that was to be stored before."""
    from anki.collection import OpChanges
    from anki.errors import NotFoundError

    try:
        note = col.get_note(note_id)
    except NotFoundError:
        return OpChanges()
    there = _state(note)
    if there == wanted or there not in seen or there[0] != wanted[0]:
        return OpChanges()
    note.fields[:] = wanted[1]
    note.tags = list(wanted[2])
    return col.update_note(note)


def _state(note: Any) -> State:
    return note.mid, tuple(note.fields), tuple(note.tags)


def _room() -> bool:
    assert mw is not None and mw.col is not None
    try:
        return disk_usage(Path(mw.col.path).parent).free > ROOM
    except OSError:
        return True


def _editor_of(note_id: int) -> Any | None:
    """The window with the note has this text already: Anki reads it anew in all others."""
    assert mw is not None
    for window in mw.app.topLevelWidgets():
        editor = getattr(window, "editor", None)
        if getattr(getattr(editor, "note", None), "id", 0) == note_id:
            return editor
    return None
