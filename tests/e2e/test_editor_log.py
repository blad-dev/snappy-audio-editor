"""The editor's steps are in the log in their order, and no word of the note (F-RUN-02)."""

from __future__ import annotations

from pathlib import Path

import aqt.editor
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import (
    activate,
    basic_audio_note,
    button_selector,
    focused,
    sound_filename,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, generate_tone, run_js, wait_for_condition


@pytest.mark.parametrize("new_editor", [False, True])
def test_the_log_has_the_editors_steps_and_no_word_of_the_note(anki_mw, new_editor: bool) -> None:
    if new_editor and not hasattr(aqt.editor, "NewEditor"):
        pytest.skip("this Anki has no new editor")
    source = Path(anki_mw.col.media.dir()) / "spoken.wav"
    generate_tone(source, 0.5)
    note = basic_audio_note(anki_mw, source.name)
    diagnostics = import_runtime_addon_module(".runtime").diagnostics()
    diagnostics.flush()
    before = diagnostics.log_path.stat().st_size
    browser = open_browser(anki_mw, (note,), new_editor=new_editor)
    try:
        select_one(browser, note.card_ids()[0])
        wait_for_single_controls(browser.editor, source.name)
        activate(browser.editor)
        run_js(browser.editor.web, "focusField(1)")
        QTest.qWait(700)
        QTest.keyClicks(focused(), "tagebuch")
        wait_for_condition(lambda: "tagebuch" in anki_mw.col.get_note(note.id).fields[1], timeout=10.0)
        click_selector(browser.editor.web, button_selector("slower"), timeout=5.0)
        wait_for_condition(lambda: sound_filename(anki_mw.col.get_note(note.id).fields[0]) != source.name, timeout=20.0)
    finally:
        close_browser(browser)
    diagnostics.flush()
    with diagnostics.log_path.open("rb") as file:
        file.seek(before)
        said = file.read().decode("utf-8")
    at = -1
    for step in (
        f"note {note.id} is shown",
        "Anki's page: key:1",
        '"cmd": "edit"',
        f"we write field [0] of note {note.id}",
    ):
        assert (at := said.find(step, at + 1)) >= 0, f"{step} is missing or too early:\n{said}"
    assert "tagebuch" not in said
