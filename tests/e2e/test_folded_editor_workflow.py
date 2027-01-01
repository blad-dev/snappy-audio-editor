"""The editor folded to one line, and beside a closed field of Anki (F-TB-25, F-TB-26)."""

from __future__ import annotations

import aqt.editor
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.dialog_helpers import open_settings_dialog, save_settings
from tests.e2e.editor_helpers import focused, sound_filename, type_into_field, wait_for_single_controls
from tests.e2e.helpers import click_selector, run_js, wait_for_condition, wait_for_js, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click, wait_for_playback
from tests.e2e.test_card_plays_as_it_opens import KINDS, _notes, _playing, browse  # noqa: F401
from tests.e2e.test_editor_settings_workflow import _editor_with_tone

ARROW = ".sae-controls .sae-fold"
HEIGHT = "document.querySelector('.sae-controls').offsetHeight"
SHOWN = (
    "Array.from(document.querySelectorAll('.sae-controls button')).filter((each) => each.offsetWidth)"
    ".map((each) => each.dataset.saeCommand ?? each.className)"
)
FIELD = "document.querySelector('.field-container .collapse-label')"


def _folded(editor, wanted: bool) -> None:
    wait_for_js_condition(editor.web, HEIGHT, lambda now: (now < 40) is wanted, timeout=5.0)


def _saved() -> bool:
    return import_runtime_addon_module(".runtime").config()["editor_folded"]


def test_one_click_folds_every_open_editor_and_the_next_ones_until_it_is_changed(anki_mw) -> None:
    configure(anki_mw)
    with (
        _editor_with_tone(anki_mw, "fold_one.wav") as (one, _),
        _editor_with_tone(anki_mw, "fold_two.wav") as (two, _n),
    ):
        trusted_click(one, ARROW)
        for editor in (one, two):
            _folded(editor, True)
        assert wait_for_js(one.web, SHOWN) == ["sae-fold", "play"]
        assert _saved() is True
        with _editor_with_tone(anki_mw, "fold_three.wav") as (three, _note):
            _folded(three, True)
            trusted_click(three, ".sae-controls")  # its middle
            for editor in (one, two, three):
                _folded(editor, False)
        assert _saved() is False


def test_the_arrow_takes_neither_the_caret_nor_what_is_typed(anki_mw) -> None:
    configure(anki_mw)
    with _editor_with_tone(anki_mw, "fold_typing.wav") as (editor, note):
        type_into_field(editor, "word", 1)
        for _ in range(2):
            trusted_click(editor, ARROW)
            QTest.qWait(300)
            QTest.keyClicks(focused(), "s")
        wait_for_condition(lambda: note.fields[1] == "wordss", timeout=5.0, message="the letters went elsewhere")


def test_folded_it_plays_edits_and_undoes_and_says_so_in_its_line(anki_mw) -> None:
    configure(anki_mw, editor_folded=True)
    with _editor_with_tone(anki_mw, "fold_edit.wav") as (editor, note):
        _folded(editor, True)
        trusted_click(editor, ".sae-controls [data-sae-command=play]")
        wait_for_playback(editor, lambda now: now["state"] == "playing")
        _folded(editor, True)
        before = sound_filename(note.fields[0])
        run_js(editor.web, "__snappy.key('volume-up')")
        said = "document.querySelector('.sae-status').textContent"
        wait_for_js_condition(editor.web, said, lambda text: "volume" in text, timeout=10.0)
        assert sound_filename(note.fields[0]) != before
        name = "getComputedStyle(document.querySelector('.sae-controls'), '::after').content"
        edited = sound_filename(note.fields[0])
        wait_for_js_condition(editor.web, name, lambda shown: shown == f'"{edited}"', timeout=3.0)
        _folded(editor, True)
        run_js(editor.web, "__snappy.key('undo')")
        wait_for_condition(lambda: sound_filename(note.fields[0]) == before, timeout=10.0)
        _folded(editor, True)


def test_graph_opens_it_and_draws_to_the_full_width(anki_mw) -> None:
    configure(anki_mw, editor_folded=True, show_graph_by_default=True)
    with _editor_with_tone(anki_mw, "fold_graph.wav") as (editor, _note):
        _folded(editor, True)
        QTest.qWait(700)
        assert wait_for_js(editor.web, "!!document.querySelector('.sae-controls canvas,.sae-graph')") is False
        trusted_click(editor, ARROW)
        graph = "document.querySelector('.sae-graph')?.getBoundingClientRect().width ?? 0"
        width = wait_for_js_condition(editor.web, graph, lambda found: found > 300, timeout=15.0)
        trusted_click(editor, ARROW)
        _folded(editor, True)
        run_js(editor.web, "__snappy.key('graph')")
        _folded(editor, False)
        assert wait_for_js_condition(editor.web, graph, bool, timeout=5.0) == pytest.approx(width, abs=2)


def test_settings_and_the_arrow_are_one_switch(anki_mw) -> None:
    configure(anki_mw)
    with _editor_with_tone(anki_mw, "fold_settings.wav") as (editor, _note):
        dialog = open_settings_dialog(anki_mw)
        click_selector(dialog, '[data-testid="editor-folded-1"]', timeout=5.0)
        save_settings(dialog)
        _folded(editor, True)
        assert _saved() is True
        trusted_click(editor, ARROW)
        _folded(editor, False)
        dialog = open_settings_dialog(anki_mw)
        open_now = "document.querySelector('[data-testid=\"editor-folded-0\"]').ariaChecked"
        wait_for_js_condition(dialog, open_now, lambda checked: checked == "true", timeout=5.0)
        dialog.close()


@pytest.mark.parametrize("hides", [True, False])
def test_with_a_closed_field_the_editor_goes_and_comes_back(anki_mw, hides: bool) -> None:
    configure(anki_mw, editor_hides_with_field=hides)
    with _editor_with_tone(anki_mw, "fold_field.wav") as (editor, _note):
        height = wait_for_js_condition(editor.web, HEIGHT, bool, timeout=5.0)
        run_js(editor.web, f"{FIELD}.click()")
        QTest.qWait(500)
        assert wait_for_js(editor.web, HEIGHT) == (0 if hides else height)
        run_js(editor.web, f"{FIELD}.click()")
        wait_for_js_condition(editor.web, HEIGHT, lambda now: now == height, timeout=5.0)


@pytest.mark.parametrize("plays", [True, False])
@pytest.mark.parametrize("browse", KINDS, indirect=True)
def test_a_field_that_anki_keeps_closed_has_no_editor_but_its_sound(anki_mw, browse, plays) -> None:  # noqa: F811
    """Anki remembers closed fields for the note type: the card opens with it closed (F-TB-26)."""
    (note,) = _notes(anki_mw, "fold_closed.mp3")
    models = anki_mw.col.models
    kind = note.note_type()
    kind["flds"][0]["collapsed"] = True
    models.update_dict(kind)
    try:
        browser = browse([note], play_hidden_fields=plays)
        select_one(browser, note.card_ids()[0])
        web = browser.editor.web
        wait_for_js_condition(web, "!!document.querySelector('.sae-controls')", bool, timeout=15.0)
        if plays:
            _playing(browser, "fold_closed.mp3")
        else:
            QTest.qWait(1200)
            assert wait_for_js(
                web, "[...document.querySelectorAll('.sae-controls audio')].every((each) => each.paused)"
            )
        assert wait_for_js(web, HEIGHT) == 0
        run_js(web, f"{FIELD}.click()")
        wait_for_js_condition(web, HEIGHT, bool, timeout=5.0)
    finally:
        kind = models.get(note.mid)
        kind["flds"][0]["collapsed"] = False
        models.update_dict(kind)


@pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="no such")
def test_it_folds_in_the_new_editor_and_an_edit_goes_in(anki_mw) -> None:
    (note,) = _notes(anki_mw, "fold_new.mp3")
    configure(anki_mw)
    browser = open_browser(anki_mw, (note,), new_editor=True)
    try:
        select_one(browser, note.card_ids()[0])
        wait_for_single_controls(browser.editor, "fold_new.mp3", timeout=15.0)
        trusted_click(browser.editor, ARROW)
        _folded(browser.editor, True)
        run_js(browser.editor.web, "__snappy.key('faster')")
        stored = lambda: anki_mw.col.get_note(note.id).fields[0]  # noqa: E731
        wait_for_condition(lambda: "fold_new__aqe" in stored(), timeout=15.0, message="the edit is not stored")
        _folded(browser.editor, True)
    finally:
        close_browser(browser)
