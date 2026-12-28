"""Mouth De-click in the editor and in Batch (SPEC C69), after the original's e2e/test_declick_workflow.py.

The clicks are real: fixtures/audio/qubodup-wet-clicks.wav, 1.95 to 2.55 s of https://freesound.org/people/qubodup/sounds/861353/
(CC0). That each sample is the original's, engine/crates/ops/tests/declick.rs shows.
"""

from __future__ import annotations

import shutil
import wave
from array import array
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
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_editor_processing_presets import preset
from tests.e2e.test_editor_processing_split_buttons_workflow import split_menu_selector, split_part

CLICKS = Path(__file__).parent / "fixtures" / "audio" / "qubodup-wet-clicks.wav"
CLEAN = CLICKS.with_name("addressable-timecode.ogg")  # the filter finds nothing in it at any sensitivity
SECONDS = (0.1795, 0.515)
QUIET = slice(12_000, 16_000)


def clicked(anki_mw, name: str) -> Path:
    source = Path(anki_mw.col.media.dir()) / name
    shutil.copyfile(CLICKS, source)
    return source


def samples(path: Path) -> array[int]:
    with wave.open(str(path)) as stream:
        assert (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) == (48_000, 1, 2)
        return array("h", stream.readframes(stream.getnframes()))


def left_of_the_clicks(source: Path, made: Path) -> list[float]:
    """How much of each click's energy is left."""
    before, after = samples(source), samples(made)
    assert len(before) == len(after)

    def energy(sound: array[int], second: float) -> int:
        center = round(second * 48_000)
        return sum((sound[i] - sound[i - 1]) ** 2 for i in range(center - 120, center + 120))

    return [energy(after, second) / energy(before, second) for second in SECONDS]


def test_the_button_takes_two_real_clicks_out_and_undo_brings_them_back(anki_mw) -> None:
    source = clicked(anki_mw, "declick_button.wav")
    original = source.read_bytes()
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, visible_editor_buttons=["aqe:play", "aqe:declick", "aqe:undo", "aqe:redo"])
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        name = click_and_wait_for_new_file(editor, note, source.parent, "declick", source.name)
        wait_for_js_condition(
            editor.web, status_js(), lambda text: text == "Reduced mouth clicks with Speech / Mouth Click."
        )
        assert max(left_of_the_clicks(source, source.with_name(name))) < 0.5
        assert samples(source)[QUIET] == samples(source.with_name(name))[QUIET], "the speech between them was changed"
        assert source.read_bytes() == original
        trusted_click(editor, button_selector("undo"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) == source.name, message="not undone")
        trusted_click(editor, button_selector("redo"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) == name, message="not redone")
    finally:
        editor.set_note(None)
        parent.close()


def test_a_clip_without_clicks_stays_as_it_is_and_the_user_hears_why(anki_mw) -> None:
    source = real_clip(anki_mw, CLEAN, "declick_clean.ogg")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, visible_editor_buttons=["aqe:play", "aqe:declick", "aqe:undo"])
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        files = sorted(source.parent.iterdir())
        trusted_click(editor, button_selector("declick"))
        wait_for_js_condition(editor.web, status_js(), lambda text: text == "No mouth clicks were found in this audio.")
        assert sound_filename(note.fields[0]) == source.name
        assert sorted(source.parent.iterdir()) == files
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("algorithm", ["speech", "decrackle", "declicker"])
def test_the_menu_runs_the_chosen_filter_and_saves_it_only_when_asked(anki_mw, algorithm: str) -> None:
    source = clicked(anki_mw, f"declick_menu_{algorithm}.wav")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, visible_editor_buttons=["aqe:play", "aqe:declick", "aqe:undo"])

    def saved() -> tuple[str, int]:
        config = anki_mw.addonManager.getConfig(ADDON_NUMERIC_ID)
        return config["declick_algorithm"], config["declick_sensitivity"]

    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, source.name)
        click_selector(editor.web, split_menu_selector("declick"), timeout=5.0)
        click_selector(editor.web, split_part("declick", f"preset-{algorithm}"), timeout=5.0)
        if algorithm == "speech":
            click_selector(editor.web, split_part("declick", "preset-strong"), timeout=5.0)
        click_selector(editor.web, split_part("declick", "run-declick"), timeout=5.0)
        name = wait_for_generated_file(note, source.parent, source.name)
        wait_for_js_condition(editor.web, status_js(), lambda text: text.startswith("Reduced mouth clicks with "))
        assert max(left_of_the_clicks(source, source.with_name(name))) < 0.9
        assert saved() == ("speech", 50)
        click_selector(editor.web, split_menu_selector("declick"), timeout=5.0)
        click_selector(editor.web, split_part("declick", "save-default"), timeout=5.0)
        wait_for_condition(lambda: saved() == (algorithm, 80 if algorithm == "speech" else 50), message="not saved")
    finally:
        editor.set_note(None)
        parent.close()


def test_batch_and_a_preset_take_the_clicks_out(anki_mw) -> None:
    source = clicked(anki_mw, "declick_batch.wav")
    note = basic_audio_note(anki_mw, source.name)

    def made() -> Path:
        name = sound_filename(anki_mw.col.get_note(note.id)["Front"])
        assert name != source.name
        return source.with_name(name)

    with browser_dialog(anki_mw, note) as dialog:
        choose(dialog, "batch-operation", "declick")
        press(dialog, "batch-declick-preset-strong")
        press(dialog, "batch-start")
        finish(dialog)
    first = made()
    assert max(left_of_the_clicks(source, first)) < 0.5
    # With a strength of 0 % nothing changes: the preset's next step runs all the same.
    steps = ("declick", {"declick_strength": 0}), ("volume_up", {"volume_step_db": 3})
    configure(anki_mw, audio_processing_presets=[preset("Clean", *steps)])
    with browser_dialog(anki_mw, anki_mw.col.get_note(note.id)) as dialog:
        choose(dialog, "batch-operation", "preset")
        press(dialog, "batch-start")
        finish(dialog)
    louder = made()
    assert louder != first
    loud, quiet = (sum(sample * sample for sample in samples(path)) for path in (louder, first))
    assert loud / quiet == pytest.approx(10 ** (3 / 10), rel=0.05)


def test_help_comes_when_it_is_opened(anki_mw) -> None:
    """P12: Help is a file of its own, which no page fetches before."""
    source = clicked(anki_mw, "declick_help.wav")
    note = basic_audio_note(anki_mw, source.name)
    editor, parent = open_editor(anki_mw, note)
    scripts = "document.querySelectorAll('script[src$=\"/editor-help.js\"]').length"
    try:
        wait_for_single_controls(editor, source.name)
        assert wait_for_js(editor.web, scripts) == 0
        for _ in range(2):
            click_selector(editor.web, ".sae-help", timeout=5.0)
            text = "document.querySelector('.sae-help-body')?.textContent ?? ''"
            wait_for_js_condition(editor.web, text, lambda value: "Mouth De-click" in value)
            click_selector(editor.web, ".sae-help", timeout=5.0)
            wait_for_js_condition(editor.web, text, lambda value: value == "")
        assert wait_for_js(editor.web, scripts) == 1
    finally:
        editor.set_note(None)
        parent.close()
