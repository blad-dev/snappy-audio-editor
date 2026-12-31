"""Undo where something other than the editor has changed the note since: it goes back to the right sound in the right
field, or is not offered. It never puts anything elsewhere."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    open_editor,
    sound_filename,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, generate_tone, wait_for_condition
from tests.e2e.persistent_undo_helpers import as_after_a_move, reset_persistent_undo_db
from tests.e2e.playback_helpers import configure
from tests.e2e.test_editor_persistent_undo_workflow import wait_for_history_button


@pytest.fixture
def edited(anki_mw):
    """A note whose sound was edited once, with no editor open: the note, its first file and the edited one."""
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw)
    media = Path(anki_mw.col.media.dir())
    source = media / "undo_edge.wav"
    generate_tone(source, 2.0)
    note = basic_audio_note(anki_mw, source.name)
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        made = click_and_wait_for_new_file(editor, note, media, "faster", source.name)
        saved: list[bool] = []
        editor.call_after_note_saved(lambda: saved.append(True))
        wait_for_condition(lambda: bool(saved) and _stored(anki_mw, note.id, 0) == made)
    finally:
        editor.set_note(None)
        parent.close()
    return note.id, source.name, made


def _stored(anki_mw, note_id: int, ord_: int) -> str:
    return sound_filename(anki_mw.col.get_note(note_id).fields[ord_])


def _undo(anki_mw, editor, note_id: int, ord_: int, wanted: str) -> None:
    wait_for_history_button(editor, "undo", disabled=False, ord_=ord_)
    click_selector(editor.web, button_selector("undo", ord_), timeout=5.0)
    wait_for_condition(lambda: _stored(anki_mw, note_id, ord_) == wanted, timeout=10.0)


def test_a_note_deleted_and_brought_back_keeps_its_history(anki_mw, edited) -> None:
    note_id, source, made = edited
    anki_mw.col.remove_notes([note_id])
    anki_mw.col.undo()
    editor, parent = open_editor(anki_mw, anki_mw.col.get_note(note_id))
    try:
        wait_for_single_controls(editor, made)
        _undo(anki_mw, editor, note_id, 0, source)
    finally:
        editor.set_note(None)
        parent.close()


def test_the_history_goes_with_a_field_that_has_another_place_now(anki_mw, edited) -> None:
    """The journal knows a field by its number (SPEC C73). No other field may change by it."""
    note_id, source, made = edited
    col = anki_mw.col
    kind = col.models.get(col.get_note(note_id).mid)
    back = col.get_note(note_id).fields[1]
    col.models.reposition_field(kind, kind["flds"][0], 1)
    col.models.update_dict(kind)
    try:
        assert col.get_note(note_id).fields[0] == back
        editor, parent = open_editor(anki_mw, col.get_note(note_id))
        try:
            wait_for_single_controls(editor, made)
            _edit(anki_mw, editor, note_id, 1, made)
            _undo(anki_mw, editor, note_id, 1, made)
            _undo(anki_mw, editor, note_id, 1, source)
            wait_for_history_button(editor, "undo", disabled=True, ord_=1)
            wait_for_history_button(editor, "redo", disabled=False, ord_=1)
            assert col.get_note(note_id).fields[0] == back
        finally:
            editor.set_note(None)
            parent.close()
    finally:
        kind = col.models.get(col.get_note(note_id).mid)
        col.models.reposition_field(kind, kind["flds"][1], 0)
        col.models.update_dict(kind)


def test_the_history_is_there_after_ankis_folder_was_moved(anki_mw, edited) -> None:
    note_id, source, made = edited
    as_after_a_move(anki_mw)
    editor, parent = open_editor(anki_mw, anki_mw.col.get_note(note_id))
    try:
        wait_for_single_controls(editor, made)
        _undo(anki_mw, editor, note_id, 0, source)
    finally:
        editor.set_note(None)
        parent.close()


def _edit(anki_mw, editor, note_id: int, ord_: int, before: str) -> str:
    click_selector(editor.web, button_selector("slower", ord_), timeout=5.0)
    wait_for_condition(lambda: _stored(anki_mw, note_id, ord_) not in ("", before), timeout=15.0)
    return _stored(anki_mw, note_id, ord_)


def test_one_window_undoes_what_the_other_has_edited(anki_mw, edited) -> None:
    note_id, source, made = edited
    one, first = open_editor(anki_mw, anki_mw.col.get_note(note_id))
    two, second = open_editor(anki_mw, anki_mw.col.get_note(note_id))
    try:
        wait_for_single_controls(one, made)
        wait_for_single_controls(two, made)
        twice = _edit(anki_mw, two, note_id, 0, made)
        one.set_note(anki_mw.col.get_note(note_id))  # as Anki's windows do after a change in another one
        wait_for_single_controls(one, twice)
        _undo(anki_mw, one, note_id, 0, made)
        _undo(anki_mw, one, note_id, 0, source)
        two.set_note(anki_mw.col.get_note(note_id))
        wait_for_single_controls(two, source)
        wait_for_history_button(two, "undo", disabled=True)
        wait_for_history_button(two, "redo", disabled=False)
        click_selector(two.web, button_selector("redo"), timeout=5.0)
        wait_for_condition(lambda: _stored(anki_mw, note_id, 0) == made, timeout=10.0)
    finally:
        for editor, parent in ((one, first), (two, second)):
            editor.set_note(None)
            parent.close()
