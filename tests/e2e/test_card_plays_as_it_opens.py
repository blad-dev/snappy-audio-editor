"""A card opened in the browser, in the review's Edit window or in Add plays its sounds by itself, without a click
anywhere (SPEC C57)."""

from __future__ import annotations

import html
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

import aqt.addcards
import aqt.editor
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import ADDON_NUMERIC_ID, import_runtime_addon_module
from tests.e2e.cursor_helpers import real_mp3, wait_for_graph
from tests.e2e.editor_helpers import basic_audio_note, button_selector, open_editor, wait_for_single_controls
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click, wait_for_playback
from tests.e2e.reviewer_helpers import reviewer_note
from tests.e2e.test_editor_voice_recording_comparison_workflow import (
    PANEL,
    finish,
    microphone,  # noqa: F401
    record_from,
)

# The file of every sound that has started on this page, from now on.
HEARD = """(() => { if (!window.__heard) { window.__heard = []; const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    const name = decodeURIComponent((this.getAttribute("src") ?? "").split("/").pop());
    return play.call(this).then((done) => { __heard.push(name); return done; }); }; } return __heard; })()"""


def _files(anki_mw, *names: str) -> tuple[str, ...]:
    source = real_mp3(anki_mw)
    for name in names:
        shutil.copyfile(source, source.with_name(name))
    return names


def _notes(anki_mw, *names: str):
    return [basic_audio_note(anki_mw, name) for name in _files(anki_mw, *names)]


# For every sound that is stopped from now on, whether it had come to its end.
STOPPED = """(() => { if (!window.__stopped) { window.__stopped = []; const pause = HTMLMediaElement.prototype.pause;
  HTMLMediaElement.prototype.pause = function () {
    if (!this.paused || this.ended) __stopped.push(this.ended); return pause.call(this); }; } return __stopped; })()"""


KINDS = [
    "classic",
    pytest.param("new", marks=pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="no such")),
]


@pytest.fixture(params=KINDS)
def browse(anki_mw, request):
    """Anki's browser on these notes, with its classic or its new editor."""
    opened = []

    def browser_on(notes, **config):
        configure(anki_mw, **{"play_on_open": True, **config})
        opened.append(open_browser(anki_mw, tuple(notes), new_editor=request.param == "new"))
        return opened[-1]

    yield browser_on
    for browser in opened:
        close_browser(browser)


def _playing(browser, name: str) -> None:
    wait_for_playback(browser.editor, lambda state: state["src"] == name and state["state"] == "playing")


def test_each_card_plays_once_and_silences_the_one_before(anki_mw, browse) -> None:
    first, second = _notes(anki_mw, "opens_one.mp3", "opens_two.mp3")
    browser = browse([first, second])
    select_one(browser, first.card_ids()[0])
    _playing(browser, "opens_one.mp3")
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    select_one(browser, second.card_ids()[0])
    _playing(browser, "opens_two.mp3")
    wait_for_playback(browser.editor, lambda state: state["state"] == "stopped")
    QTest.qWait(400)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == ["opens_two.mp3"])


def test_a_sound_that_is_far_too_loud_by_fault_is_passed_over_until_it_was_played(anki_mw, browse) -> None:
    """SPEC C85."""
    fields = import_runtime_addon_module(".editor_fields")
    first, second = _notes(anki_mw, "loud_by_fault.mp3", "loud_other.mp3")
    fields.remember_too_loud("loud_by_fault.mp3", 18.2)
    browser = browse([first, second])
    select_one(browser, second.card_ids()[0])
    _playing(browser, "loud_other.mp3")
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    select_one(browser, first.card_ids()[0])
    wait_for_single_controls(browser.editor, "loud_by_fault.mp3")
    QTest.qWait(600)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [])
    trusted_click(browser.editor, button_selector("play"))
    _playing(browser, "loud_by_fault.mp3")
    select_one(browser, second.card_ids()[0])
    _playing(browser, "loud_other.mp3")
    select_one(browser, first.card_ids()[0])
    _playing(browser, "loud_by_fault.mp3")


def test_the_other_card_of_the_note_plays_too_and_several_cards_are_silent(anki_mw, browse) -> None:
    source = real_mp3(anki_mw)
    note = anki_mw.col.new_note(anki_mw.col.models.by_name("Basic (and reversed card)"))
    note["Front"], note["Back"] = f"a [sound:{source.name}]", "b"
    anki_mw.col.add_note(note, anki_mw.col.decks.id("Default"))
    browser = browse([note])
    one, other = note.card_ids()
    select_one(browser, one)
    _playing(browser, source.name)
    wait_for_playback(browser.editor, lambda state: state["state"] == "stopped")
    select_one(browser, other)
    _playing(browser, source.name)
    browser.table.select_all()
    wait_for_js_condition(
        browser.editor.web,
        "[...document.querySelectorAll('.sae-controls audio')].every((audio) => audio.paused)",
        lambda silent: silent is True,
    )


@pytest.mark.parametrize("why", ["turned off", "preview"])
def test_it_is_silent_when(anki_mw, browse, monkeypatch, why: str) -> None:
    first, second = _notes(anki_mw, "silent_one.mp3", "silent_two.mp3")
    browser = browse([first, second])
    if why == "preview":
        # Anki closes it with the browser, also when this test has failed.
        monkeypatch.setattr(browser, "_previewer", SimpleNamespace(cancel_timer=lambda: None, close=lambda: None))
        monkeypatch.setattr(browser, "_renderPreview", lambda: None)
    else:
        configure(anki_mw, play_on_open=False)
    select_one(browser, second.card_ids()[0])
    wait_for_playback(browser.editor, lambda state: state["src"] is not None or state["state"] == "stopped")
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    select_one(browser, first.card_ids()[0])
    QTest.qWait(800)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [])
    monkeypatch.undo()


def test_an_open_menu_keeps_its_file(anki_mw, browse) -> None:
    """The next sound would change the file under it: "Copy to field" then copied another one than the user saw."""
    source = real_mp3(anki_mw)
    for name in ("menu_one.mp3", "menu_two.mp3"):
        shutil.copyfile(source, source.with_name(name))
    note = basic_audio_note(anki_mw, "menu_one.mp3", "menu_two.mp3")
    browser = browse([note], visible_editor_buttons=["aqe:play", "aqe:copy-file"])
    select_one(browser, note.card_ids()[0])
    _playing(browser, "menu_one.mp3")
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    click_selector(browser.editor.web, '.sae-controls [data-sae-command="copy-file"]', timeout=5.0)
    wait_for_js_condition(browser.editor.web, "!!document.querySelector('.sae-menu')", bool)
    wait_for_playback(browser.editor, lambda state: state["state"] == "stopped")
    QTest.qWait(400)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [])
    shown = "document.querySelector('.sae-controls').dataset.saeSource"
    wait_for_js_condition(browser.editor.web, shown, lambda name: name == "menu_one.mp3")


def test_ankis_preview_silences_the_editor(anki_mw, browse) -> None:
    [note] = _notes(anki_mw, "previewed.mp3")
    browser = browse([note], playback_speed_percent=25)
    select_one(browser, note.card_ids()[0])
    _playing(browser, "previewed.mp3")
    wait_for_js_condition(browser.editor.web, STOPPED, lambda stopped: stopped == [])
    browser.onTogglePreview()
    try:
        # A Mac of GitHub's stood still for 9 s while the preview opened: what counts is that the sound was cut short.
        wait_for_playback(browser.editor, lambda state: state["state"] == "stopped", timeout=20.0)
        wait_for_js_condition(browser.editor.web, STOPPED, lambda stopped: stopped[:1] == [False])
    finally:
        browser._previewer.close()


@pytest.fixture
def reviewed(anki_mw):
    """The question of a new card is shown, whose front and back have a sound each."""
    front, back = _files(anki_mw, "asked & heard.mp3", "answers.mp3")
    note, deck, _field = reviewer_note(anki_mw, back)
    note["Front"] = f"Prompt [sound:{html.escape(front)}]"
    anki_mw.col.update_note(note)
    anki_mw.col.decks.select(deck)
    anki_mw.moveToState("review")
    wait_for_condition(lambda: anki_mw.reviewer.state == "question", timeout=10.0, message="no question")
    yield note, front, back
    anki_mw.moveToState("deckBrowser")


def _answer(anki_mw) -> None:
    anki_mw.reviewer._showAnswer()
    wait_for_condition(lambda: anki_mw.reviewer.state == "answer", timeout=10.0, message="no answer")


def test_the_card_under_review_keeps_its_answer_to_itself_in_the_browser(anki_mw, browse, reviewed) -> None:
    """Browse, or B, shows it there: until the answer is shown only the question's sounds are heard."""
    note, front, back = reviewed
    [other] = _notes(anki_mw, "not_under_review.mp3")
    browser = browse([note, other])
    select_one(browser, other.card_ids()[0])
    _playing(browser, "not_under_review.mp3")
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    select_one(browser, note.card_ids()[0])
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [front], timeout=10.0)
    wait_for_playback(browser.editor, lambda state: state["state"] == "stopped")
    QTest.qWait(400)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [front])
    _answer(anki_mw)
    select_one(browser, other.card_ids()[0])
    select_one(browser, note.card_ids()[0])
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard[-2:] == [front, back], timeout=10.0)


@contextmanager
def _edit_window(anki_mw, kind: str) -> Iterator[Any]:
    name = "NewEditCurrent" if kind == "new" else "EditCurrent"
    window = aqt.dialogs.open(name, anki_mw)
    try:
        yield window.editor
    finally:
        window.close()
        wait_for_condition(lambda: aqt.dialogs._dialogs[name][1] is None, timeout=9.0, message="the window stays open")


@pytest.mark.parametrize("kind", KINDS)
def test_the_edit_window_plays_the_question_and_all_once_the_answer_is_shown(anki_mw, reviewed, kind: str) -> None:
    _note, front, back = reviewed
    configure(anki_mw, play_on_open_in_review=True)
    with _edit_window(anki_mw, kind) as editor:
        _listen(editor)
        wait_for_playback(editor, lambda state: unquote(state["src"] or "") == front and state["state"] == "playing")
        wait_for_playback(editor, lambda state: state["state"] == "stopped")
        QTest.qWait(400)
        assert back not in wait_for_js_condition(editor.web, HEARD, lambda heard: heard is not None)
    _answer(anki_mw)
    with _edit_window(anki_mw, kind) as editor:
        _listen(editor)
        wait_for_js_condition(editor.web, HEARD, lambda heard: heard[-1:] == [back], timeout=15.0)


@pytest.mark.parametrize("kind", KINDS)
def test_the_edit_window_is_silent_when_that_is_turned_off(anki_mw, reviewed, kind: str) -> None:
    configure(anki_mw, play_on_open=True, play_on_open_in_add=True, play_on_open_in_review=False)
    with _edit_window(anki_mw, kind) as editor:
        _listen(editor)
        QTest.qWait(800)
        wait_for_js_condition(editor.web, HEARD, lambda heard: heard == [])


def _listen(editor) -> None:
    wait_for_js_condition(editor.web, HEARD, lambda heard: heard is not None, timeout=15.0)
    wait_for_js_condition(editor.web, "document.querySelectorAll('.sae-controls').length", bool, timeout=15.0)


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("kind", KINDS)
def test_a_note_opened_in_the_add_window_plays_once(anki_mw, kind: str, on: bool) -> None:
    """As with Create Copy in the browser. A pinned field's sound is not heard again after each Add."""
    name, second = _files(anki_mw, "copied.mp3", "copied_next.mp3")
    configure(anki_mw, play_on_open_in_add=on)
    new = kind == "new"
    window = (aqt.addcards.NewAddCards if new else aqt.addcards.AddCards)(anki_mw)
    deck = anki_mw.col.decks.id("Default")

    def opened(*names: str) -> None:
        note = anki_mw.col.new_note(anki_mw.col.models.by_name("Basic"))
        note["Front"] = "copy " + " ".join(f"[sound:{each}]" for each in names)
        anki_mw.col.add_note(note, deck)
        window.set_note(note, deck)

    try:
        web = window.editor.web
        opened(name)
        _listen(window.editor)
        if on:
            _playing(window, name)
            wait_for_playback(window.editor, lambda state: state["state"] == "stopped")
        else:
            QTest.qWait(800)
            wait_for_js_condition(web, HEARD, lambda heard: heard == [])
            return
        before = len(wait_for_js_condition(web, HEARD, lambda heard: heard is not None))
        opened(name, second)
        wait_for_js_condition(web, HEARD, lambda heard: heard[before:] == [second], timeout=10.0)
        QTest.qWait(400)
        wait_for_js_condition(web, HEARD, lambda heard: heard[before:] == [second])
    finally:
        window._close()


def test_the_users_attempts_stay_when_the_notes_other_card_is_selected(anki_mw, browse, microphone) -> None:  # noqa: F811
    """With several files in the field, the next one to be heard took them away."""
    source = real_mp3(anki_mw)
    for name in ("attempt_one.mp3", "attempt_two.mp3"):
        shutil.copyfile(source, source.with_name(name))
    note = anki_mw.col.new_note(anki_mw.col.models.by_name("Basic (and reversed card)"))
    note["Front"], note["Back"] = "a [sound:attempt_one.mp3] [sound:attempt_two.mp3]", "b"
    anki_mw.col.add_note(note, anki_mw.col.decks.id("Default"))
    browser = browse([note], visible_editor_buttons=PANEL)
    one, other = note.card_ids()
    select_one(browser, one)
    _playing(browser, "attempt_one.mp3")
    click_selector(browser.editor.web, button_selector("play"), timeout=5.0)  # no more by itself
    click_graph_and_wait(browser.editor)
    record_from(browser.editor, 0)
    finish(browser.editor)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard is not None)
    select_one(browser, other)
    QTest.qWait(800)
    wait_for_graph(browser.editor, lambda state: state["take"] is not None)
    wait_for_js_condition(browser.editor.web, HEARD, lambda heard: heard == [])


def test_another_window_with_an_editor_is_silent(anki_mw) -> None:
    [note] = _notes(anki_mw, "edited.mp3")
    anki_mw.addonManager.writeConfig(ADDON_NUMERIC_ID, anki_mw.addonManager.addonConfigDefaults(ADDON_NUMERIC_ID))
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, "edited.mp3")
        QTest.qWait(600)
        wait_for_playback(editor, lambda state: state["state"] == "stopped")
    finally:
        editor.set_note(None)
        parent.close()
