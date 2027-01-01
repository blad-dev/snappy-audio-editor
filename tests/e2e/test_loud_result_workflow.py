"""A result that an edit made far too loud by fault does not play by itself (SPEC C85).

The engine's reply is given the fault: which results get it is for the engine's own tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from anki.sound import SoundOrVideoTag
from aqt import gui_hooks
from PyQt6.QtTest import QTest

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.cursor_helpers import real_mp3
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    open_editor,
    sound_filename,
)
from tests.e2e.helpers import wait_for_condition, wait_for_js, wait_for_selector
from tests.e2e.playback_helpers import configure, playback_js, stop_audio, trusted_click, wait_for_playback
from tests.e2e.test_editor_processing_presets import preset
from tests.e2e.test_editor_undo_redo_workflow import wait_for_status

FASTER = ("faster", {"speed_step": 1.25})
CONVERT = ("convert", {"target_format": "flac"})
WARNING = "This result is 18 dB louder than the original. Lower your volume before you play it."


def anki_plays(*names: str) -> list[str]:
    """Which of these sounds Anki plays as it shows a side that has them."""
    tags = [SoundOrVideoTag(name) for name in names]
    gui_hooks.av_player_will_play_tags(tags, "answer", None)
    return [tag.filename for tag in tags]


@pytest.fixture
def faulty(monkeypatch) -> list[float]:
    """By how much the next results are too loud; the ones after them are right."""
    client = import_runtime_addon_module(".runtime").client()
    request = client.request
    faults: list[float] = []

    def request_too_loud(method: str, params: dict[str, Any], **kwargs: Any) -> int:
        answered = kwargs.get("on_reply")

        def on_reply(reply: dict[str, Any]) -> Any:
            if faults:
                reply["ok"]["louder_db"] = faults.pop(0)
            return answered(reply)

        return request(method, params, **({**kwargs, "on_reply": on_reply} if method == "render" else kwargs))

    monkeypatch.setattr(client, "request", request_too_loud)
    return faults


def test_a_result_far_too_loud_waits_for_play(anki_mw, faulty) -> None:
    """It waits after the edit and after Redo; Play plays it, and Undo plays the old sound as always."""
    configure(anki_mw, repeat_playback_by_default=False)
    source = real_mp3(anki_mw, "editor_far_too_loud.mp3")
    media_dir = Path(anki_mw.col.media.dir())
    note = basic_audio_note(anki_mw, source.name)

    def waits() -> None:
        wait_for_status(editor, WARNING)
        for _ in range(5):  # nor does it begin a little later
            QTest.qWait(100)
            assert wait_for_js(editor.web, playback_js())["state"] == "stopped"

    def shows(name: str) -> None:
        wait_for_condition(lambda: sound_filename(note.fields[0]) == name, timeout=10.0)

    editor, parent = open_editor(anki_mw, note)
    try:
        faulty.append(18.2)
        trusted_click(editor, button_selector("faster"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) != source.name, timeout=10.0)
        loud = sound_filename(note.fields[0])
        waits()
        assert anki_plays(loud, source.name) == [source.name]  # in the review and in a preview
        trusted_click(editor, button_selector("play"))
        wait_for_playback(editor, lambda state: state["src"] == loud and state["state"] == "playing")
        wait_for_condition(lambda: anki_plays(loud, source.name) == [loud, source.name], timeout=5.0)

        trusted_click(editor, button_selector("undo"))
        shows(source.name)
        wait_for_playback(editor, lambda state: state["src"] == source.name and state["state"] == "playing")
        trusted_click(editor, button_selector("redo"))
        shows(loud)
        waits()

        click_and_wait_for_new_file(editor, note, media_dir, "slower", loud)
        wait_for_playback(editor, lambda state: state["src"] != loud and state["state"] == "playing")
    finally:
        stop_audio(editor)
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize(
    ("steps", "warned"),
    [((FASTER, CONVERT), True), ((FASTER, ("loudness", {})), False)],
    ids=["stays-loud", "right-level-at-the-end"],
)
def test_a_step_of_a_preset_far_too_loud_counts_unless_loudness_follows(anki_mw, faulty, steps, warned: bool) -> None:
    configure(anki_mw, audio_processing_presets=[preset("Two steps", *steps)])
    source = real_mp3(anki_mw, f"editor_loud_preset_{warned}.mp3")
    note = basic_audio_note(anki_mw, source.name)
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_selector(editor.web, button_selector("preset"), timeout=10.0)
        faulty.append(18.2)
        trusted_click(editor, button_selector("preset"))
        wait_for_condition(lambda: sound_filename(note.fields[0]) != source.name, timeout=20.0)
        wait_for_status(editor, WARNING if warned else "Two steps")
        assert not faulty
    finally:
        stop_audio(editor)
        editor.set_note(None)
        parent.close()
