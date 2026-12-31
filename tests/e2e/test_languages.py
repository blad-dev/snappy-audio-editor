"""Anki in another language (F-UX-01): the pages come in it."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.cursor_helpers import real_clip, wait_for_graph
from tests.e2e.editor_helpers import basic_audio_note, button_selector, open_editor
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import (
    click_selector,
    run_js,
    trusted_pointer_to_selector,
    wait_for_condition,
    wait_for_js_condition,
)
from tests.e2e.playback_helpers import configure, wait_for_playback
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
