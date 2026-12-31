"""Anki in another language (F-UX-01): the pages come in it."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.cursor_helpers import graph_state, real_clip, shift_drag, wait_for_graph
from tests.e2e.editor_helpers import activate, basic_audio_note, button_selector, focused, open_editor, type_into_field
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import (
    click_selector,
    run_js,
    trusted_pointer_to_selector,
    wait_for_condition,
    wait_for_js,
    wait_for_js_condition,
)
from tests.e2e.playback_helpers import configure, wait_for_playback
from tests.e2e.reviewer_helpers import leave_review, prepare_reviewer, show_answer
from tests.e2e.test_add_waits_for_the_edit import Window, slow_edits, window  # noqa: F401
from tests.e2e.test_card_plays_as_it_opens import HEARD, KINDS
from tests.e2e.test_editor_voice_recording_comparison_workflow import (
    PANEL,
    finish,
    microphone,  # noqa: F401
    record_from,
)


def test_the_editor_and_the_settings_are_in_ankis_language(anki_mw, monkeypatch) -> None:
    runtime = import_runtime_addon_module(".runtime")
    host = import_runtime_addon_module(".dialog_host").host()
    monkeypatch.setattr(runtime, "language", lambda: "de")
    configure(anki_mw, visible_editor_buttons=["aqe:play"])  # without Settings its tab warns, with a picture
    note = basic_audio_note(anki_mw, real_clip(anki_mw, name="german.ogg").name)
    editor, parent = open_editor(anki_mw, note)
    try:
        play = button_selector("play")
        wait_for_js_condition(editor.web, f"!!document.querySelector({play!r})", bool, timeout=10.0)
        # The tooltips and the menus are in a script of their own, which comes with the pointer.
        trusted_pointer_to_selector(editor.web, play, click=False)
        tooltip = "document.querySelector('.sae-tooltip:not([hidden])')?.textContent ?? ''"
        wait_for_js_condition(editor.web, tooltip, lambda text: "abspielen" in text, timeout=10.0)
        menu = "document.querySelector('[data-sae-menu=\"play\"]')"
        editor.web.eval(f"{menu}.click()")
        text = "document.querySelector('.sae-popover')?.textContent ?? ''"
        wait_for_js_condition(editor.web, text, lambda shown: "Wiederhol" in shown, timeout=10.0)
    finally:
        editor.set_note(None)
        parent.close()
    host.discard()
    runtime.open_settings()
    dialog = host._kept
    try:
        title = "document.querySelector('h1')?.textContent"
        wait_for_js_condition(dialog, title, lambda shown: shown and shown.startswith("Einstellungen"), timeout=10.0)
        # The pictures are not in the language's folder.
        dialog.run_js("document.querySelector('[data-testid=settings-tab-general]')?.click()")
        pictures = "[...document.querySelectorAll('img')].map((image) => image.src)"
        found = wait_for_js_condition(dialog, pictures, lambda found: bool(found), timeout=5.0)
        assert all("/web/" in src and "/web/de/" not in src for src in found), found
    finally:
        dialog.close()
        host.discard()
        monkeypatch.undo()
        host.prepare()
        wait_for_condition(host.is_ready, timeout=20.0, message="the kept window")


@pytest.fixture
def choose(anki_mw) -> Iterator[Callable[[str], None]]:
    """Save another language, as Settings do."""
    runtime = import_runtime_addon_module(".runtime")
    host = import_runtime_addon_module(".dialog_host").host()

    def chosen(language: str) -> None:
        runtime.save_config({**runtime.config(), "language": language})

    yield chosen
    chosen("")
    assert import_runtime_addon_module(".l10n").language() == "en"
    wait_for_condition(host.is_ready, timeout=20.0, message="the kept window")


def _play_says(editor, text: str) -> None:
    shown = f"document.querySelector({button_selector('play')!r})?.textContent"
    wait_for_js_condition(editor.web, shown, lambda found: found == text, timeout=10.0)


@pytest.mark.parametrize("kind", KINDS)
def test_an_open_editor_changes_its_language_at_once_and_loses_nothing(anki_mw, choose, kind: str) -> None:
    """SPEC C15: what was just typed is Anki's, the histories are ours, and each click still counts once."""
    configure(anki_mw)
    name = real_clip(anki_mw, name="language.ogg").name
    note = basic_audio_note(anki_mw, name)
    browser = open_browser(anki_mw, (note,), new_editor=kind == "new")
    try:
        select_one(browser, note.card_ids()[0])
        editor = browser.editor
        _play_says(editor, "Play")
        QTest.qWait(1000)
        click_selector(editor.web, button_selector("faster"), timeout=5.0)
        wait_for_condition(lambda: name not in _stored(anki_mw, note)[0], timeout=15.0, message="no edit")
        wait_for_playback(editor, lambda state: state["state"] in ("playing", "stopped"))
        QTest.qWait(1000)
        editor.web.setFocus()
        run_js(editor.web, "focusField(1)")
        QTest.qWait(500)
        QTest.keyClicks(QApplication.focusWidget(), "abc")
        choose("de")
        _play_says(editor, "Abspielen")
        QTest.keyClicks(QApplication.focusWidget(), "def")
        wait_for_condition(
            lambda: _stored(anki_mw, note)[1].endswith("abcdef"), timeout=5.0, message="letters are gone"
        )
        wait_for_js_condition(editor.web, "document.querySelectorAll('.sae-controls').length", lambda count: count == 1)
        trusted_pointer_to_selector(editor.web, button_selector("play"), click=False)
        tooltip = (
            "[...document.querySelectorAll('.sae-tooltip:not([hidden])')].map((each) => each.textContent).join('|')"
        )
        wait_for_js_condition(editor.web, tooltip, lambda text: "abspielen" in text and "|" not in text, timeout=10.0)
        wait_for_js_condition(editor.web, HEARD, lambda heard: heard is not None)
        click_selector(editor.web, button_selector("play"), timeout=5.0)
        wait_for_js_condition(editor.web, HEARD, lambda heard: len(heard) == 1, timeout=5.0)
        click_selector(editor.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(lambda: name in _stored(anki_mw, note)[0], timeout=10.0, message="Undo does nothing")
        choose("")
        _play_says(editor, "Play")
    finally:
        close_browser(browser)


def _stored(anki_mw, note) -> list[str]:
    return anki_mw.col.get_note(note.id).fields


def test_what_is_set_in_the_toolbars_goes_on_in_the_other_language(anki_mw, choose) -> None:
    """The picked file, the graph with its selection, markers and part in view, and the values of the menus that nobody
    saved, also those of a field that this note does not have."""
    configure(anki_mw, visible_editor_buttons=[*PANEL, "aqe:faster"])
    first, second = (real_clip(anki_mw, name=name).name for name in ("one.ogg", "two.ogg"))
    note = basic_audio_note(anki_mw, first)
    note["Front"] = f"[sound:{first}] and [sound:{second}]"
    anki_mw.col.update_note(note)
    editor, parent = open_editor(anki_mw, note)
    try:
        _play_says(editor, "Play")
        run_js(editor.web, "__snappy.pickFile(__snappy.fields.get(0), 1)")
        click_graph_and_wait(editor)
        run_js(editor.web, "__snappy.menus.setViewport(__snappy.fields.get(0), 100, 900)")
        shift_drag(editor, 0.25, 0.75)
        chosen = "[0,3].map((at) => __snappy.quickValue(at, 'volume_step_db'))"
        run_js(editor.web, "[0,3].forEach((at) => __snappy.setLocal(at, 'volume_step_db', 3 + at))")
        run_js(editor.web, "__snappy.setPause(__snappy.fields.get(0), 2.5); __snappy.fields.get(0).repeat = false")
        looks = ("selection", "viewportStartMs", "viewportEndMs", "sourceFilename", "markersMs")
        before = graph_state(editor)
        assert before["selection"] and before["viewportEndMs"] == 900
        for language, play in (("de", "Abspielen"), ("ru", "Воспроизвести"), ("", "Play")):
            choose(language)
            _play_says(editor, play)
            wait_for_graph(editor, lambda state: state["hasTrack"] and state["viewportEndMs"] == 900, timeout=15.0)
            after = graph_state(editor)
            assert {key: after[key] for key in looks} == {key: before[key] for key in looks}
            field = "(({file, repeat, pause}) => [file, repeat, pause])(__snappy.fields.get(0))"
            assert wait_for_js(editor.web, field) == [1, False, 2.5]
            assert wait_for_js(editor.web, chosen) == [3, 6]
        assert wait_for_js(editor.web, "document.querySelectorAll('.sae-graph').length") == 1
    finally:
        editor.set_note(None)
        parent.close()


def test_a_new_note_loses_nothing_while_an_edit_runs(window: Window, choose) -> None:  # noqa: F811
    """What is typed in the Add window is nowhere else yet, and the edit still has to put its sound beside it."""
    editor = window.editor
    window.edit()
    choose("de")  # in the middle of the edit
    activate(editor)
    run_js(editor.web, "focusField(1)")
    QTest.qWait(300)
    QTest.keyClicks(focused(), "abc")
    _play_says(editor, "Abspielen")
    QTest.keyClicks(focused(), "def")
    QTest.qWait(300)
    window.add()
    front = window.wait_for_note()
    assert front.startswith("word [sound:") and "__aqe_" in front
    note = window.mw.col.db.scalar("select max(id) from notes")
    assert window.mw.col.get_note(note)["Back"] == "abcdef"


def test_a_number_being_typed_in_a_menu_counts(anki_mw, choose) -> None:
    configure(anki_mw)
    note = basic_audio_note(anki_mw, real_clip(anki_mw, name="number.ogg").name)
    editor, parent = open_editor(anki_mw, note)
    try:
        _play_says(editor, "Play")
        run_js(editor.web, "document.querySelector('[data-sae-menu=\"volume\"]').click()")
        number = "document.querySelector('.sae-popover [data-sae-number]')"
        wait_for_js_condition(editor.web, f"!!{number}", bool, timeout=10.0)
        editor.web.setFocus()
        run_js(editor.web, f"{number}.focus(); {number}.select()")
        wait_for_js_condition(editor.web, f"document.activeElement === {number}", bool, timeout=5.0)
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(QApplication.focusWidget(), "7")
        wait_for_js_condition(editor.web, f"{number}.value", lambda value: value == "7", timeout=5.0)
        choose("de")
        _play_says(editor, "Abspielen")
        value = "__snappy.quickValue(0, 'volume_step_db')"
        wait_for_js_condition(editor.web, value, lambda found: found == 7, timeout=5.0)
    finally:
        editor.set_note(None)
        parent.close()


def test_a_sound_taken_out_by_hand_comes_back_with_its_history(anki_mw, choose) -> None:
    configure(anki_mw)
    name = real_clip(anki_mw, name="taken.ogg").name
    note = basic_audio_note(anki_mw, name)
    editor, parent = open_editor(anki_mw, note)
    try:
        _play_says(editor, "Play")
        type_into_field(editor, "no audio")
        source = "String(__snappy.fields.get(0)?.filename)"
        wait_for_js_condition(editor.web, source, lambda found: found == "null", timeout=10.0)
        choose("de")
        _play_says(editor, "Abspielen")
        wait_for_js_condition(editor.web, "__snappy.fields.get(0).filename === null", bool, timeout=5.0)
        type_into_field(editor, f"[sound:{name}]")
        wait_for_js_condition(editor.web, source, lambda found: found == name, timeout=10.0)
    finally:
        editor.set_note(None)
        parent.close()


def test_the_toolbar_on_a_card_changes_its_language_too(anki_mw, choose) -> None:
    configure(anki_mw, enable_reviewer_editor=True)
    answer = "{{FrontSide}}<hr id=answer>Here:{{aqe-audio-panel:Back}} after"
    reviewer, _note, _clip, _ord = prepare_reviewer(anki_mw, "language_on_a_card.mp3", answer=answer)
    show_answer(reviewer)
    says = "document.querySelector('.sae-controls [data-sae-command=play]')?.textContent"
    try:
        opened = "document.querySelectorAll('.sae-review-open').length"
        wait_for_js_condition(reviewer.web, opened, lambda count: count == 1)
        click_selector(reviewer.web, ".sae-review-open")
        wait_for_js_condition(reviewer.web, says, lambda found: found == "Play", timeout=10.0)
        choose("de")
        wait_for_js_condition(reviewer.web, says, lambda found: found == "Abspielen", timeout=10.0)
        shown = "[document.querySelectorAll('.sae-controls').length, document.body.textContent.includes('Here:')]"
        assert wait_for_js(reviewer.web, shown) == [1, True]
    finally:
        leave_review(anki_mw)


def test_attempts_that_are_not_saved_keep_the_language_until_the_next_note(anki_mw, choose, microphone) -> None:  # noqa: F811
    configure(anki_mw, visible_editor_buttons=PANEL)
    clip = real_clip(anki_mw, name="attempts.ogg").name
    note, other = basic_audio_note(anki_mw, clip), basic_audio_note(anki_mw, clip)
    editor, parent = open_editor(anki_mw, note)
    try:
        _play_says(editor, "Play")
        click_graph_and_wait(editor)
        record_from(editor, 0)
        choose("de")
        finish(editor)
        choose("ru")
        QTest.qWait(800)
        _play_says(editor, "Play")
        wait_for_graph(editor, lambda state: state["take"] is not None)
        editor.set_note(other)
        _play_says(editor, "Воспроизвести")
    finally:
        editor.set_note(None)
        parent.close()


def test_settings_come_again_in_the_language_just_applied(anki_mw, choose) -> None:
    settings = import_runtime_addon_module(".settings_dialog")
    configure(anki_mw)
    dialog = settings.open_settings()
    title = "document.querySelector('h1')?.textContent"
    wait_for_js_condition(dialog, title, bool, timeout=15.0)
    config = settings._open[1].view()["config"]
    settings._open[1].on_command(
        dialog, {"cmd": "settings-save", "config": {**config, "language": "de"}, "apply": True}
    )
    again = settings._open[0]
    assert again is not dialog
    try:
        wait_for_js_condition(again, title, lambda shown: shown and shown.startswith("Einstellungen"), timeout=15.0)
        assert "Einstellungen" in again.windowTitle()
    finally:
        again.close()
    assert settings._open is None


def test_the_dialogs_read_from_right_to_left_where_anki_does(anki_mw, monkeypatch) -> None:
    from anki import lang

    host = import_runtime_addon_module(".dialog_host").host()
    monkeypatch.setattr(lang, "current_lang", "ar")
    host.discard()
    host.prepare()
    wait_for_condition(host.is_ready, timeout=20.0, message="the kept window")
    try:
        wait_for_js_condition(host._kept, "document.documentElement.dir", lambda found: found == "rtl", timeout=5.0)
    finally:
        monkeypatch.undo()
        host.discard()
        host.prepare()
        wait_for_condition(host.is_ready, timeout=20.0, message="the kept window")
