"""De-reverb in the editor and in Batch (SPEC C81).

The echo is real: fixtures/audio/echoing-sermon.ogg, four seconds of https://freesound.org/s/629851/ (CC0). What each
method does to the sound, engine/crates/engine/tests/stdio.rs shows.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.browser_helpers import browser_dialog, choose, finish, press
from tests.e2e.conftest import ADDON_NUMERIC_ID
from tests.e2e.cursor_helpers import real_clip
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    open_editor,
    sound_filename,
    status_js,
    wait_for_generated_file,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_editor_processing_split_buttons_workflow import split_menu_selector, split_part

SERMON = Path(__file__).parent / "fixtures" / "audio" / "echoing-sermon.ogg"


def test_the_button_takes_the_echo_out_and_undo_brings_it_back(anki_mw) -> None:
    source = real_clip(anki_mw, SERMON, "dereverb_button.ogg")
    original = source.read_bytes()
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, visible_editor_buttons=["aqe:play", "aqe:dereverb", "aqe:undo", "aqe:redo"])
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        name = click_and_wait_for_new_file(editor, note, source.parent, "dereverb", source.name)
        wait_for_js_condition(editor.web, status_js(), lambda text: text == "Reduced room echo: Standard.")
        assert name.endswith(".ogg")
        assert source.read_bytes() == original
        trusted_click(editor, button_selector("undo"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) == source.name, message="not undone")
        trusted_click(editor, button_selector("redo"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) == name, message="not redone")
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize(("method", "label"), [("wpe", "Gentle"), ("both", "Strong")])
def test_the_menu_runs_the_chosen_method_and_saves_it_only_when_asked(anki_mw, method: str, label: str) -> None:
    source = real_clip(anki_mw, SERMON, f"dereverb_menu_{method}.ogg")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, visible_editor_buttons=["aqe:play", "aqe:dereverb", "aqe:undo"])

    def saved() -> str:
        return anki_mw.addonManager.getConfig(ADDON_NUMERIC_ID)["dereverb_algorithm"]

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        click_selector(editor.web, split_menu_selector("dereverb"), timeout=5.0)
        click_selector(editor.web, split_part("dereverb", f"preset-{method}"), timeout=5.0)
        click_selector(editor.web, split_part("dereverb", "run-dereverb"), timeout=5.0)
        wait_for_generated_file(note, source.parent, source.name)
        wait_for_js_condition(editor.web, status_js(), lambda text: text == f"Reduced room echo: {label}.")
        assert saved() == "deep_filter"
        click_selector(editor.web, split_menu_selector("dereverb"), timeout=5.0)
        click_selector(editor.web, split_part("dereverb", "save-default"), timeout=5.0)
        wait_for_condition(lambda: saved() == method, message="not saved")
    finally:
        editor.set_note(None)
        parent.close()


def test_batch_takes_the_echo_out(anki_mw) -> None:
    source = real_clip(anki_mw, SERMON, "dereverb_batch.ogg")
    note = basic_audio_note(anki_mw, source.name)
    with browser_dialog(anki_mw, note) as dialog:
        choose(dialog, "batch-operation", "dereverb")
        press(dialog, "batch-dereverb-engine-wpe")
        press(dialog, "batch-start")
        finish(dialog)
    name = sound_filename(anki_mw.col.get_note(note.id)["Front"])
    assert name != source.name
    assert source.with_name(name).is_file()
