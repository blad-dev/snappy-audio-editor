"""Add pressed while a sound is still being made waits for it, in both of Anki's Add windows (SPEC C65)."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import aqt.addcards
import pytest
from aqt.utils import closeTooltip
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import activate, button_selector, type_into_field, wait_for_single_controls
from tests.e2e.helpers import (
    click_selector,
    run_js,
    trusted_pointer_to_selector,
    wait_for_condition,
    wait_for_js_condition,
)
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_new_editor_workflow import ADD, FIELDS, a_moment, focused, put_in, tone

NEW = pytest.param("new", marks=pytest.mark.skipif(not hasattr(aqt.addcards, "NewAddCards"), reason="no such"))
STATUS = "document.querySelector('.sae-status')?.textContent ?? ''"


class Window:
    """An Add window with a sound in its first field, whose edits take ``seconds``."""

    def __init__(self, anki_mw: Any, kind: str, name: str) -> None:
        self.new, self.mw = kind == "new", anki_mw
        if self.new:
            self.window = aqt.addcards.NewAddCards(anki_mw)
            self.window.load_new_note(notetype_id=anki_mw.col.models.by_name("Basic")["id"])
            self.editor = self.window.editor
            wait_for_js_condition(self.editor.web, FIELDS, lambda fields: fields == ["", ""], timeout=15.0)
            # Anki may tell late of a change of the test before: its page reads the note anew, without what is put in.
            for _attempt in range(3):
                put_in(self.editor, 0, f"word [sound:{name}]")
                a_moment(1.0)
                if name in str(wait_for_js_condition(self.editor.web, FIELDS)):
                    break
        else:
            self.window = aqt.addcards.AddCards(anki_mw)
            note = anki_mw.col.new_note(anki_mw.col.models.by_name("Basic"))
            note["Front"] = f"word [sound:{name}]"
            self.window.set_note(note, anki_mw.col.decks.id("Default"))
            self.editor = self.window.editor
        wait_for_single_controls(self.editor, name, timeout=15.0)
        a_moment(1.0)
        self.before = anki_mw.col.note_count()

    def edit(self) -> None:
        trusted_pointer_to_selector(self.editor.web, button_selector("slower"), click=False)
        wait_for_js_condition(self.editor.web, "!!window.__snappyLazy", bool)  # it has the Stop button
        trusted_click(self.editor, button_selector("slower"))
        self.says("Processing")

    def says(self, text: str) -> None:
        wait_for_js_condition(self.editor.web, STATUS, lambda shown: text in shown, timeout=5.0)

    def add(self, how: str = "button") -> None:
        if how == "key":
            activate(self.editor)
            if self.new:
                run_js(self.editor.web, "focusField(1)")
                a_moment(0.1)
            QTest.keyClick(focused(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        elif self.new:
            run_js(self.editor.web, ADD)
        else:
            self.window.addButton.click()

    @property
    def added(self) -> int:
        return self.mw.col.note_count() - self.before

    def wait_for_note(self) -> str:
        wait_for_condition(lambda: self.added > 0, timeout=10.0, message="Anki added no note")
        a_moment(0.7)
        assert self.added == 1
        return self.mw.col.get_note(self.mw.col.db.scalar("select max(id) from notes"))["Front"]


@pytest.fixture
def slow_edits(monkeypatch) -> dict[str, Any]:
    """Each edit's result comes a second late, or is the ``reply`` in here."""
    edits = import_runtime_addon_module(".editor_edits")
    add_to_media: Callable[..., Any] = edits._add_to_media
    how: dict[str, Any] = {"seconds": 1.0, "reply": None}

    def slowly(reply: Any, *more: Any) -> Any:
        until = time.monotonic() + how["seconds"]
        while time.monotonic() < until and how["seconds"]:
            time.sleep(0.02)
        if how["reply"]:
            Path(reply["ok"]["output"]).unlink()  # the next test looks for files left over
        return add_to_media(how["reply"] or reply, *more)

    monkeypatch.setattr(edits, "_add_to_media", slowly)
    return how


@pytest.fixture(params=["classic", NEW])
def window(anki_mw, request, slow_edits) -> Iterator[Window]:
    configure(anki_mw)
    opened = Window(anki_mw, request.param, tone(anki_mw, "add_waits.wav"))
    yield opened
    if not opened.new:
        opened.editor.set_note(None)
    closeTooltip()  # Anki's "Added"
    opened.window._close()


@pytest.mark.parametrize("how", ["button", "key"])
def test_the_note_gets_the_new_sound(window: Window, how: str) -> None:
    window.edit()
    window.add(how)
    a_moment(0.2)
    window.add(how)  # impatient
    assert window.added == 0
    assert "__aqe_" in window.wait_for_note()


@pytest.mark.parametrize("answers", [True, False], ids=["late", "never"])
def test_an_edit_that_still_waits_for_what_was_typed_counts(window: Window, monkeypatch, answers: bool) -> None:
    """It begins once the page has said what the fields have now: slowly on a busy computer. A page that never says so
    does not hold the note back for good."""
    if window.new:
        later = "setTimeout(() => look(asked), 800)" if answers else "undefined"
        look = f"__snappyN.look = (asked) => asked === undefined ? look() : {later};"
        run_js(window.editor.web, f"{{ const look = __snappyN.look.bind(__snappyN); {look} }}")
    else:
        saved = window.editor.call_after_note_saved

        def slowly(callback: Callable[[], Any], keepFocus: bool = False) -> None:  # noqa: N803 - as Anki calls it
            if not keepFocus:  # Anki's own
                saved(callback)
            elif answers:
                QTimer.singleShot(800, lambda: saved(callback, keepFocus=True))

        monkeypatch.setattr(window.editor, "call_after_note_saved", slowly)
    type_into_field(window.editor, "typed", 1)
    trusted_click(window.editor, button_selector("slower"))
    a_moment(0.1)
    window.add()
    assert ("__aqe_" in window.wait_for_note()) == answers


@pytest.mark.parametrize("why", ["it fails", "it is stopped"])
def test_nothing_is_added_when(window: Window, slow_edits, why: str) -> None:
    """The user hears why, and decides."""
    if why == "it fails":
        slow_edits["reply"] = {"error": {"code": "AQE-AUDIO-001", "message": "No luck."}}
    else:
        slow_edits["seconds"] = 5.0  # its Stop comes after a while
    window.edit()
    window.add()
    if why == "it fails":
        window.says("No luck.")
    else:
        click_selector(window.editor.web, "[data-testid=sae-stop-0]", timeout=4.0)
        window.says("Stopped")
        slow_edits["seconds"] = 0
    a_moment(1.5)
    assert window.added == 0
    window.add()
    assert "[sound:add_waits.wav]" in window.wait_for_note()


def test_what_goes_wrong_beside_the_edit_does_not_hold_the_note_back(window: Window) -> None:
    """A graph that fails meanwhile is no reason: the edit the user waits for succeeds."""
    graph = import_runtime_addon_module(".editor_graph")
    window.edit()
    window.add()
    a_moment(0.2)
    editor = import_runtime_addon_module(".new_editor").of(window.editor) if window.new else window.editor
    session = import_runtime_addon_module(".editor_session").session_of(editor)
    graph.graph_failed(editor, session, 1, {"message": "No graph."})
    assert "__aqe_" in window.wait_for_note()
