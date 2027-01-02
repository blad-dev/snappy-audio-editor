"""Undo where something other than the editor has changed the note since: it goes back to the right sound in the right
field, or is not offered. It never puts anything elsewhere."""

from __future__ import annotations

from pathlib import Path

import aqt.editor
import pytest
from aqt.operations import CollectionOp
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    open_editor,
    sound_filename,
    three_audio_field_note,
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
    _ankis_saves_are_done(anki_mw)
    return note.id, source.name, made


def _ankis_saves_are_done(anki_mw) -> None:
    """Anki stores what the page sends one after the other in a thread: each time the whole note, as it was then."""
    done: list[bool] = []
    anki_mw.taskman.run_in_background(lambda: None, lambda _future: done.append(True))
    wait_for_condition(lambda: bool(done))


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


def test_the_history_goes_with_the_note_into_another_note_type(anki_mw, edited) -> None:
    """Change Note Type puts the sound into another field. What stands there now is not touched by Undo."""
    note_id, source, made = edited
    col = anki_mw.col
    other = three_audio_field_note(anki_mw, ("one.wav", "two.wav", "three.wav"))
    back = col.get_note(note_id).fields[1]
    info = col.models.change_notetype_info(old_notetype_id=col.get_note(note_id).mid, new_notetype_id=other.mid)
    request = info.input
    request.note_ids.extend([note_id])
    request.new_fields[:] = [1, 0, -1]  # the front into the second field, the back into the first
    col.models.change_notetype_of_notes(request)
    assert col.get_note(note_id).fields[0] == back and _stored(anki_mw, note_id, 1) == made
    editor, parent = open_editor(anki_mw, col.get_note(note_id))
    try:
        wait_for_single_controls(editor, made)
        _undo(anki_mw, editor, note_id, 1, source)
        assert [col.get_note(note_id).fields[ord_] for ord_ in (0, 2)] == [back, ""]
    finally:
        editor.set_note(None)
        parent.close()


def test_a_copy_of_the_note_has_edits_of_its_own(anki_mw, edited) -> None:
    """Two notes with one sound: what is edited and undone in the copy leaves the first note as it is."""
    note_id, source, made = edited
    col = anki_mw.col
    copy = col.new_note(col.get_note(note_id).note_type())
    copy.fields[:] = col.get_note(note_id).fields
    col.add_note(copy, col.decks.id("Default"))
    first = list(col.get_note(note_id).fields)
    editor, parent = open_editor(anki_mw, col.get_note(copy.id))
    try:
        wait_for_single_controls(editor, made)
        _edit(anki_mw, editor, copy.id, 0, made)
        _undo(anki_mw, editor, copy.id, 0, made)
        assert col.get_note(note_id).fields == first
        editor.set_note(col.get_note(note_id))
        wait_for_single_controls(editor, made)
        _undo(anki_mw, editor, note_id, 0, source)
        assert _stored(anki_mw, copy.id, 0) == made
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("new_editor", [False, True])
@pytest.mark.parametrize("sound", ["the same", "another"])
def test_a_change_from_outside_during_an_edit_is_not_written_over(
    anki_mw, edited, new_editor: bool, sound: str
) -> None:
    """A sync, AnkiConnect or another window writes the note while the engine works for the browser's editor."""
    if new_editor and not hasattr(aqt.editor, "NewEditor"):
        pytest.skip("this Anki has no new editor")
    note_id, source, made = edited
    col = anki_mw.col
    note = col.get_note(note_id)
    name = made if sound == "the same" else source
    browser = open_browser(anki_mw, (note,), new_editor=new_editor)
    try:
        select_one(browser, note.card_ids()[0])
        wait_for_single_controls(browser.editor, made)
        wait_for_history_button(browser.editor, "undo", disabled=False)
        # Anki's new editor stores a note by itself 0.6 s after it shows it, over what was changed since: not our fault.
        # On a slow computer it is much later (2027-01-02). Told to save, it does all that at once, and says when.
        QTest.qWait(1000)
        saved: list[bool] = []
        browser.editor.call_after_note_saved(lambda: saved.append(True), keepFocus=True)
        wait_for_condition(lambda: bool(saved), timeout=15.0)
        client = import_runtime_addon_module(".runtime").client()
        asked = client._next_id
        click_selector(browser.editor.web, button_selector("slower"), timeout=5.0)
        wait_for_condition(lambda: client._next_id > asked, timeout=5.0)
        outside = [f"Written on the phone [sound:{name}]", "Also there"]

        def write(col):
            note = col.get_note(note_id)
            note.fields[:] = outside
            return col.update_note(note)

        CollectionOp(anki_mw, write).run_in_background(initiator=None)
        wait_for_condition(
            lambda: not client._pending and col.get_note(note_id).fields[1] == "Also there", timeout=15.0
        )
        QTest.qWait(700)  # what would come too late
        front, back = col.get_note(note_id).fields
        assert front.startswith("Written on the phone [sound:") and back == "Also there"
        if sound == "another":
            assert front == outside[0]
    finally:
        close_browser(browser)
