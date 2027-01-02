"""A user leaves the field while its sound is edited, comes back with the keyboard and types on."""

from __future__ import annotations

from pathlib import Path

import aqt.editor
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

from tests.e2e.editor_helpers import (
    activate,
    basic_audio_note,
    button_selector,
    focused,
    open_editor,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, generate_tone, run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.test_new_editor_workflow import new_editor, open_html_view  # noqa: F401

CLASSIC_AND_NEW = [
    "classic",
    pytest.param("new", marks=pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="no new editor")),
]
FOCUSED = "document.querySelector('.field-container[data-index=\"0\"]').contains(document.activeElement)"


@pytest.mark.parametrize("text", ["", "x y"])
@pytest.mark.parametrize("leaves", ["with Tab", "for another window", "for another window, two edits"])
@pytest.mark.parametrize("view", ["rich", "html"])
@pytest.mark.parametrize("kind", CLASSIC_AND_NEW)
def test_what_is_typed_after_an_edit_never_lands_in_the_sounds_name(anki_mw, request, kind, view, leaves, text) -> None:
    """Anki puts the caret where it was when the field was left. The sound's name is longer since then: the letters went
    into it, and the card had lost its sound."""
    source = Path(anki_mw.col.media.dir()) / "caret_after.wav"
    generate_tone(source, 0.5)
    note = basic_audio_note(anki_mw, source.name)
    if kind == "new":
        editor, parent = request.getfixturevalue("new_editor"), None
        editor.set_note(note)
    else:
        editor, parent = open_editor(anki_mw, note)
    other = QLineEdit()

    def field() -> str:
        return anki_mw.col.get_note(note.id).fields[0].replace("&nbsp;", " ")

    def at_the_sound() -> None:
        wait_for_js_condition(editor.web, FOCUSED, bool, timeout=5.0)
        QTest.qWait(150)

    try:
        wait_for_single_controls(editor, source.name, timeout=15.0)
        activate(editor)
        if view == "html":
            open_html_view(editor, f"Prompt [sound:{source.name}]", 0)
        else:
            run_js(editor.web, "focusField(0)")
        at_the_sound()
        activate(editor)  # GitHub's Linux has no window manager: a closed window can take it along
        page = focused()
        QTest.keyClicks(page, text)
        wait_for_condition(lambda: field().endswith(f"]{text}"), timeout=5.0)
        for _ in text[1:2]:
            QTest.keyClick(page, Qt.Key.Key_Left)
        QTest.qWait(300)
        if leaves == "with Tab":
            QTest.keyClick(page, Qt.Key.Key_Tab)
            wait_for_js_condition(editor.web, f"!{FOCUSED}", bool, timeout=5.0)
        for _ in range(2 if "two" in leaves else 1):
            before = field()
            click_selector(editor.web, button_selector("volume-up"))
            if "window" in leaves and not other.isVisible():
                other.show()
                other.activateWindow()
                other.setFocus()
            wait_for_condition(lambda before=before: "__aqe_" in field() and field() != before, timeout=10.0)
            QTest.qWait(300)
        sound = field().partition("]")[0]
        if other.isVisible():
            other.close()
            activate(editor)
        else:
            QTest.keyClick(page, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
        at_the_sound()
        QTest.keyClicks(focused(), "qz")
        wait_for_condition(lambda: "qz" in field(), timeout=5.0, message="not where it was")
        wanted = [f"{sound}]{text[:2]}qz{text[2:]}"]
        if (kind, view, leaves) == ("new", "html", "with Tab"):  # Tab goes to our toolbar: Anki then takes the end
            wanted.append(f"{sound}]{text}qz")
        assert field() in wanted
    finally:
        other.close()
        editor.set_note(None)
        if parent is not None:
            parent.close()


# What comes late on a slow computer, until the user is back in the field and has typed the first letter.
LATE_SCRIPT = """(() => { const add = document.head.appendChild.bind(document.head);
    document.head.appendChild = (node) => node.src?.includes("editor-lazy")
        ? ((window.__come = () => { document.head.appendChild = add; add(node); }), node) : add(node); })()"""


@pytest.mark.parametrize(
    "late",
    ["our script", "our script, and the edit is done first", "our message", "nothing, and the field is not left"],
)
@pytest.mark.parametrize("view", ["rich", "html"])
@pytest.mark.parametrize("kind", CLASSIC_AND_NEW)
def test_the_caret_is_right_also_when_a_slow_computer_is_late(anki_mw, request, monkeypatch, kind, view, late) -> None:
    source = Path(anki_mw.col.media.dir()) / "caret_late.wav"
    generate_tone(source, 0.5)
    note = basic_audio_note(anki_mw, source.name)
    if kind == "new":
        editor, parent = request.getfixturevalue("new_editor"), None
        editor.set_note(note)
    else:
        editor, parent = open_editor(anki_mw, note)
    other = QLineEdit()
    held: list[str] = []

    def field() -> str:
        return anki_mw.col.get_note(note.id).fields[0].replace("&nbsp;", " ")

    try:
        wait_for_single_controls(editor, source.name, timeout=15.0)
        activate(editor)
        if view == "html":
            open_html_view(editor, f"Prompt [sound:{source.name}]", 0)
        else:
            run_js(editor.web, "focusField(0)")
        wait_for_js_condition(editor.web, FOCUSED, bool, timeout=5.0)
        QTest.qWait(450)
        if late.startswith("our script"):
            run_js(editor.web, LATE_SCRIPT)
        elif late == "our message":
            evaluate = editor.web.evalWithCallback

            def later(js: str, cb) -> None:
                if "w.__snappy.receive(x)" in js and "setFields(" not in js:
                    held.append(js)
                else:
                    evaluate(js, cb)

            monkeypatch.setattr(editor.web, "evalWithCallback", later)
        click_selector(editor.web, button_selector("volume-up"))
        if late.endswith("done first"):
            wait_for_condition(lambda: "__aqe_" in (field() if kind == "new" else editor.note.fields[0]), timeout=10.0)
            QTest.qWait(100)
        if late.startswith("our"):
            other.show()
            other.activateWindow()
            other.setFocus()
        wait_for_condition(lambda: "__aqe_" in field(), timeout=10.0)
        QTest.qWait(300)
        sound = field().partition("]")[0]
        if other.isVisible():
            other.close()
            activate(editor)
        elif (
            QApplication.focusWidget() is None
        ):  # Anki's progress window had it, on a slow disk; no desktop gives it back
            activate(editor)
        wait_for_js_condition(editor.web, FOCUSED, bool, timeout=5.0)
        QTest.qWait(150)
        QTest.keyClicks(focused(), "q")
        QTest.qWait(50)
        if late.startswith("our script"):
            run_js(editor.web, "window.__come?.()")
        elif late == "our message":
            monkeypatch.setattr(editor.web, "evalWithCallback", evaluate)
            for js in held:
                editor.web.eval(js)
        wait_for_condition(lambda: field() == f"{sound}]q", timeout=3.0, message="not with the first letter alone")
        QTest.keyClicks(focused(), "z")
        wait_for_condition(lambda: "z" in field(), timeout=5.0)
        assert field() == f"{sound}]qz"
    finally:
        other.close()
        editor.set_note(None)
        if parent is not None:
            parent.close()
