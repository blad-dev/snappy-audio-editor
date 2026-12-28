"""A selection cancelled in the real page (SPEC C67): with the X, and with Escape, which else closes an Add window."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import aqt.addcards
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from tests.e2e.cursor_helpers import audio_ms_js, is_range, real_clip, shift_drag, wait_for_graph
from tests.e2e.editor_helpers import activate, button_selector, wait_for_single_controls
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, set_repeat, trusted_click
from tests.e2e.test_new_editor_workflow import FIELDS, a_moment, focused, put_in

NEW = pytest.param("new", marks=pytest.mark.skipif(not hasattr(aqt.addcards, "NewAddCards"), reason="no such"))
CROSS = "[data-testid=sae-cancel-selection-0]"


@pytest.fixture(params=["classic", NEW])
def window(anki_mw, request) -> Iterator[Any]:
    """An Add window with a sound, its graph and a selection."""
    configure(anki_mw)
    sound = f"word [sound:{real_clip(anki_mw).name}]"
    if request.param == "new":
        window = aqt.addcards.NewAddCards(anki_mw)
        window.load_new_note(notetype_id=anki_mw.col.models.by_name("Basic")["id"])
        wait_for_js_condition(window.editor.web, FIELDS, lambda fields: fields == ["", ""], timeout=15.0)
        put_in(window.editor, 0, sound)
    else:
        window = aqt.addcards.AddCards(anki_mw)
        note = anki_mw.col.new_note(anki_mw.col.models.by_name("Basic"))
        note["Front"] = sound
        window.set_note(note, anki_mw.col.decks.id("Default"))
    wait_for_single_controls(window.editor, real_clip(anki_mw).name, timeout=15.0)
    a_moment(1.0)
    click_graph_and_wait(window.editor)
    select(window.editor)
    yield window
    if request.param == "classic":
        window.editor.set_note(None)
    window._close()


def select(editor: Any) -> None:
    shift_drag(editor, 0.25, 0.75)
    is_part(editor)


def is_part(editor: Any) -> None:
    wait_for_graph(
        editor, lambda state: is_range(state["selection"], *(state["durationMs"] * at for at in (0.25, 0.75)), 10)
    )


def is_whole(editor: Any) -> None:
    wait_for_graph(editor, lambda state: is_range(state["selection"], 0, state["durationMs"]))


def test_the_x_cancels_it_and_undo_brings_it_back(window) -> None:
    editor = window.editor
    trusted_click(editor, CROSS)
    is_whole(editor)
    trusted_click(editor, button_selector("undo"))
    is_part(editor)
    trusted_click(editor, button_selector("redo"))
    is_whole(editor)


@pytest.mark.parametrize("repeat", [False, True])
def test_a_clip_that_plays_is_heard_to_its_end(window, repeat: bool) -> None:
    """A part plays from a copy that ends where the part does: with the selection gone it ended there all the same."""
    editor = window.editor
    set_repeat(editor, repeat)
    trusted_click(editor, ".sae-selection-toolbar [data-sae-command=play]")
    duration = wait_for_graph(editor, lambda state: True)["durationMs"] / 1000
    wait_for_js_condition(editor.web, audio_ms_js(), lambda ms: ms > duration * 400)
    trusted_click(editor, CROSS)
    # In one go: with Repeat it began again from the start, which takes three times as long.
    wait_for_js_condition(editor.web, audio_ms_js(), lambda ms: ms > duration * 850, timeout=duration * 0.45 + 1)


def test_escape_cancels_it_once_and_closes_the_window_as_ever(window, monkeypatch) -> None:
    closed: list[str] = []
    for name in ("close", "reject"):
        monkeypatch.setattr(window, name, lambda *_: closed.append("closed"), raising=False)
    editor = window.editor
    activate(editor)

    def escape() -> None:
        QTest.keyClick(focused(), Qt.Key.Key_Escape)
        a_moment(0.5)

    trusted_click(editor, ".sae-selection-toolbar [data-sae-command=play]")
    escape()
    is_whole(editor)
    assert closed == []

    select(editor)
    run_js(editor.web, "focusField(1)")
    a_moment()
    QTest.keyClicks(focused(), "typed")
    escape()
    wait_for_condition(lambda: bool(closed), timeout=5.0, message="Escape is not Anki's")
    is_part(editor)
    monkeypatch.undo()
