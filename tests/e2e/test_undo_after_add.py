"""The edits of the Add window can be undone once the note is added, from both of Anki's Add windows (SPEC C70)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.e2e.editor_helpers import button_selector, open_editor, sound_filename, wait_for_single_controls
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.persistent_undo_helpers import reset_persistent_undo_db
from tests.e2e.playback_helpers import configure
from tests.e2e.test_add_waits_for_the_edit import NEW, Window
from tests.e2e.test_new_editor_workflow import SOURCES, tone


@pytest.fixture(params=["classic", NEW])
def window(anki_mw, request) -> Iterator[Window]:
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw)
    opened = Window(anki_mw, request.param, tone(anki_mw, "undo_after_add.wav"))
    yield opened
    if not opened.new:
        opened.editor.set_note(None)
    opened.window._close()


def test_the_edits_of_the_add_window_can_be_undone_in_the_added_note(anki_mw, window: Window) -> None:
    names = ["undo_after_add.wav"]
    for command in ("slower", "volume-up"):
        click_selector(window.editor.web, button_selector(command), timeout=5.0)
        shown = wait_for_js_condition(
            window.editor.web, SOURCES, lambda now, had=tuple(names): len(now) == 1 and now[0] not in had, timeout=10.0
        )
        names += shown
    window.add()
    assert names[-1] in window.wait_for_note()
    note = anki_mw.col.get_note(anki_mw.col.db.scalar("select max(id) from notes"))

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, names[-1])
        for before in reversed(names[:-1]):
            click_selector(editor.web, button_selector("undo"), timeout=10.0)  # once the button is on
            wait_for_condition(lambda name=before: sound_filename(note.fields[0]) == name, message=f"not {before}")
        assert note.fields[0] == "word [sound:undo_after_add.wav]"
    finally:
        editor.set_note(None)
        parent.close()
