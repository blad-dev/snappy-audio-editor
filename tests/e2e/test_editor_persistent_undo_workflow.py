"""Persistent undo across editor sessions (F-HIS-02).

Ported from the original's e2e/test_editor_persistent_undo_workflow.py.

Features: C60, C62.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from aqt import gui_hooks
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import close_browser, open_browser
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import (
    activate,
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    focused,
    open_editor,
    press_shortcut,
    sound_filename,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, generate_tone, run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.persistent_undo_helpers import reset_persistent_undo_db
from tests.e2e.test_new_editor_workflow import all_is_written


def wait_for_history_button(editor, command: str, *, disabled: bool, ord_: int = 0) -> None:
    wait_for_js_condition(
        editor.web,
        f"(() => {{ const b = document.querySelector({button_selector(command, ord_)!r}); "
        "return b ? { disabled: b.disabled === true } : null; })()",
        lambda state: state is not None and state["disabled"] is disabled,
        timeout=10.0,
    )


def test_persistent_undo_restores_last_edit_after_reopening_editor(anki_mw) -> None:
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_persistent_undo_source.wav"
    generate_tone(source, 2.0)
    note = basic_audio_note(anki_mw, source.name)

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        generated = click_and_wait_for_new_file(editor, note, media_dir, "faster", source.name)
    finally:
        editor.set_note(None)
        parent.close()

    reopened, reopened_parent = open_editor(anki_mw, note)
    try:
        wait_for_history_button(reopened, "undo", disabled=False)
        click_selector(reopened.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(
            lambda: sound_filename(note.fields[0]) == source.name,
            timeout=5.0,
            message="Persistent undo did not restore the original audio reference",
        )
        assert generated != source.name
        assert (media_dir / generated).is_file()
    finally:
        reopened.set_note(None)
        reopened_parent.close()


def test_redo_comes_though_anki_stores_the_old_text_at_that_moment(anki_mw, monkeypatch) -> None:
    """Anki's page saves a field 600 ms after it changed: also after our Undo, when it has not made that yet. Anki then
    has the old text in the note for a moment, and the answer on what Redo can do came just then (a slow Mac,
    2027-01-01)."""
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_persistent_undo_late.wav"
    generate_tone(source, 2.0)
    note = basic_audio_note(anki_mw, source.name)
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        click_and_wait_for_new_file(editor, note, media_dir, "faster", source.name)
    finally:
        editor.set_note(None)
        parent.close()

    old = note.fields[0]
    fields = import_runtime_addon_module(".editor_fields")
    history = import_runtime_addon_module(".runtime").persistent_undo()
    show_file, forward = fields.show_file, history.forward
    came: list[bool] = []

    def show(editor, *args) -> None:
        run_js(editor.web, "for (const end = performance.now() + 400; performance.now() < end; );")
        show_file(editor, *args)

    def read(target, limit, done) -> None:
        def answer(rows) -> None:
            came.append(any(fields.session_of(reopened).unseen.values()))
            note.fields[0] = old
            done(rows)
            gui_hooks.editor_did_fire_typing_timer(note)

        forward(target, limit, answer)

    reopened, reopened_parent = open_editor(anki_mw, note)
    try:
        wait_for_history_button(reopened, "undo", disabled=False)
        monkeypatch.setattr(fields, "show_file", show)
        monkeypatch.setattr(history, "forward", read)
        click_selector(reopened.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(lambda: came == [True], timeout=5.0, message="the page had made the Undo already")
        wait_for_history_button(reopened, "redo", disabled=False)
        assert sound_filename(note.fields[0]) == source.name
    finally:
        reopened.set_note(None)
        reopened_parent.close()


def test_persistent_undo_is_unavailable_after_original_media_is_removed(anki_mw) -> None:
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_persistent_undo_missing_source.wav"
    generate_tone(source, 2.0)
    note = basic_audio_note(anki_mw, source.name)

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        generated = click_and_wait_for_new_file(editor, note, media_dir, "faster", source.name)
    finally:
        editor.set_note(None)
        parent.close()

    def removed() -> bool:
        # Windows refuses while Anki's media server still sends the clip to the closed page.
        try:
            source.unlink()
        except PermissionError:
            return False
        return True

    wait_for_condition(removed, message="the original to be free")
    reopened, reopened_parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(reopened, generated)
        wait_for_history_button(reopened, "undo", disabled=True)
        assert sound_filename(note.fields[0]) == generated
    finally:
        reopened.set_note(None)
        reopened_parent.close()


def test_files_deleted_as_unused_are_neither_brought_back_nor_needed(anki_mw) -> None:
    """Check Media deletes what no note uses: here the file an open editor's edits started from."""
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_undo_deleted_source.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        made = click_and_wait_for_new_file(editor, note, media_dir, "faster", source.name)
        wait_for_history_button(editor, "undo", disabled=False)

        def removed() -> bool:
            try:
                source.unlink()
            except PermissionError:
                return False
            return True

        wait_for_condition(removed, message="the original to be free")
        click_selector(editor.web, button_selector("undo"))
        status = "(({dataset, textContent}) => [dataset.kind, textContent])(document.querySelector('.sae-status'))"
        _kind, said = wait_for_js_condition(editor.web, status, lambda now: now[0] == "error")
        assert said.startswith("AQE-MEDIA-002: The referenced audio file was not found"), said
        assert sound_filename(note.fields[0]) == made

        again = click_and_wait_for_new_file(editor, note, media_dir, "faster", made)
        assert (media_dir / again).is_file()
    finally:
        editor.set_note(None)
        parent.close()


def test_older_history_goes_on_behind_an_edit_undone_in_the_editor(anki_mw) -> None:
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_undo_older_source.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    names = [source.name]
    for _session in range(2):  # an edit yesterday, and one today
        editor, parent = open_editor(anki_mw, note)
        try:
            wait_for_single_controls(editor, names[-1])
            names.append(click_and_wait_for_new_file(editor, note, media_dir, "faster", names[-1]))
            wait_for_history_button(editor, "undo", disabled=False)
            if len(names) == 3:
                for expected in (names[1], names[0]):
                    wait_for_history_button(editor, "undo", disabled=False)
                    click_selector(editor.web, button_selector("undo"))
                    wait_for_condition(lambda name=expected: sound_filename(note.fields[0]) == name, message="undo")
        finally:
            editor.set_note(None)
            parent.close()


def _history(editor, note, command: str, expected: str) -> None:
    """Press Undo or Redo once it is ready; the field shows ``expected`` then."""
    wait_for_history_button(editor, command, disabled=False)
    click_selector(editor.web, button_selector(command))
    wait_for_condition(lambda: sound_filename(note.fields[0]) == expected, message=f"{command} to {expected}")


def test_redo_goes_on_after_the_note_was_left(anki_mw) -> None:
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_stored_redo_source.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    names = [source.name]

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        for _edit in range(2):
            names.append(click_and_wait_for_new_file(editor, note, media_dir, "faster", names[-1]))
        _history(editor, note, "undo", names[1])  # with the editor's own Undo, and left there
    finally:
        editor.set_note(None)
        parent.close()

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, names[1])
        _history(editor, note, "undo", names[0])  # from the stored history
        _history(editor, note, "redo", names[1])
        _history(editor, note, "redo", names[2])
        wait_for_history_button(editor, "redo", disabled=True)
        _history(editor, note, "undo", names[1])
        _history(editor, note, "undo", names[0])
    finally:
        editor.set_note(None)
        parent.close()

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, names[0])
        _history(editor, note, "redo", names[1])
        made = click_and_wait_for_new_file(editor, note, media_dir, "faster", names[1])  # goes on from there
        wait_for_history_button(editor, "redo", disabled=True)
        _history(editor, note, "undo", names[1])
        _history(editor, note, "undo", names[0])
        _history(editor, note, "redo", names[1])
        _history(editor, note, "redo", made)  # the newest way, as after any new edit
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("stopped", [False, True], ids=["failed", "stopped"])
def test_an_edit_without_a_result_leaves_the_stored_history_that_was_still_being_read(
    anki_mw, monkeypatch, stopped: bool
) -> None:
    """On a slow disk: Faster is clicked before what can be undone is known, and fails or is stopped."""
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / f"editor_stored_history_late_{stopped}.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    names = [source.name]
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        for _edit in range(2):
            names.append(click_and_wait_for_new_file(editor, note, media_dir, "faster", names[-1]))
        _history(editor, note, "undo", names[1])
    finally:
        editor.set_note(None)
        parent.close()

    runtime = import_runtime_addon_module(".runtime")
    client, disk_is_free = runtime.client(), threading.Event()
    request = client.request
    rendered: list[str] = []

    def render_fails(method, params, **more):
        if method != "render":
            return request(method, params, **more)

        rendered.append(method)
        if stopped:
            return 0  # no answer: the user stops it

        def fail() -> None:
            more["callback"]({"error": {"code": "AQE-RENDER-001", "message": "No space left."}})

        QTimer.singleShot(0, fail)
        return 0

    monkeypatch.setattr(client, "request", render_fails)
    runtime.persistent_undo()._submit(lambda: disk_is_free.wait(20))
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, names[1])
        click_selector(editor.web, button_selector("faster"), timeout=5.0)
        wait_for_condition(lambda: bool(rendered), timeout=5.0, message="nothing was rendered")
        if stopped:
            editor.web.eval("__snappy.key('stop')")  # the shortcut: the button comes only after a while
        disk_is_free.set()
        wait_for_history_button(editor, "undo", disabled=False)
        wait_for_history_button(editor, "redo", disabled=False)
        _history(editor, note, "redo", names[2])
    finally:
        disk_is_free.set()
        editor.set_note(None)
        parent.close()


def test_redo_passes_no_version_when_undo_went_from_this_session_into_the_stored_history(anki_mw) -> None:
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / "editor_stored_redo_order.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    names = [source.name]
    for _session in range(2):
        editor, parent = open_editor(anki_mw, note)
        try:
            wait_for_single_controls(editor, names[-1])
            names.append(click_and_wait_for_new_file(editor, note, media_dir, "faster", names[-1]))
            wait_for_history_button(editor, "undo", disabled=False)
            if len(names) == 3:
                for command, expected in (("undo", 1), ("undo", 0), ("redo", 1), ("redo", 2)):
                    _history(editor, note, command, names[expected])
        finally:
            editor.set_note(None)
            parent.close()


@pytest.mark.parametrize("new_editor", [False, True], ids=["classic", "new"])
def test_redo_makes_again_what_ankis_undo_took_back(anki_mw, new_editor: bool) -> None:
    """SPEC C62: Anki joins the edits of a note into one step, so one Ctrl+Z in the browser takes back all of them."""
    reset_persistent_undo_db(anki_mw)
    media_dir = Path(anki_mw.col.media.dir())
    source = media_dir / f"editor_ankis_undo_{'new' if new_editor else 'classic'}.wav"
    generate_tone(source, 1.0)
    note = basic_audio_note(anki_mw, source.name)
    browser = open_browser(anki_mw, (note,), new_editor=new_editor)
    editor = browser.editor

    def stored() -> str:
        return sound_filename(anki_mw.col.get_note(note.id).fields[0])

    def written() -> None:
        """Anki's page can store an older reading of the note over an edit, for a moment: our script corrects that."""
        if type(editor).__name__ == "NewEditor":  # Anki 25.09 has none, and opens the classic one
            all_is_written(editor)

    def edit(command: str, before: str) -> str:
        written()
        wait_for_history_button(editor, command, disabled=False)
        click_selector(editor.web, button_selector(command), timeout=5.0)
        wait_for_condition(lambda: stored() != before, timeout=20.0, message=f"{command} was not stored")
        written()
        wait_for_single_controls(editor, stored(), timeout=10.0)
        return stored()

    try:
        wait_for_single_controls(editor, source.name, timeout=15.0)
        activate(editor)
        faster = edit("faster", source.name)
        slower = edit("slower", faster)
        QTest.qWait(900)  # Anki's page stores the note once more after a change
        QTest.keyClick(focused(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        wait_for_condition(lambda: stored() == source.name, timeout=10.0, message="Anki's Undo did not take both back")
        wait_for_single_controls(editor, source.name, timeout=10.0)
        wait_for_history_button(editor, "redo", disabled=False)
        press_shortcut(editor, "Y")
        wait_for_condition(lambda: stored() == faster, timeout=10.0, message="our Redo's keys did nothing")
        wait_for_single_controls(editor, faster, timeout=10.0)
        assert edit("redo", faster) == slower
        wait_for_history_button(editor, "redo", disabled=True)
        assert edit("undo", slower) == faster
        assert edit("undo", faster) == source.name
        # Anki's Redo brings back what its Undo took, if it comes before the page stores the note once more.
        assert edit("faster", source.name) != source.name
        latest = edit("slower", stored())
        QTest.qWait(900)
        QTest.keyClick(focused(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        wait_for_condition(lambda: stored() != latest, timeout=10.0, message="Anki's Undo did nothing")
        redo = browser.form.actionRedo
        wait_for_condition(redo.isEnabled, timeout=5.0, message="Anki offers no Redo")
        redo.trigger()
        wait_for_condition(lambda: stored() == latest, timeout=10.0, message="Anki's Redo did nothing")
        wait_for_single_controls(editor, latest, timeout=10.0)
        assert edit("undo", latest) != latest
    finally:
        close_browser(browser)
