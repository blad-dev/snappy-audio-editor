"""A sound that one note or editor lets go of can still be another's, or the original of one: it stays then.

Features: C14, C17 to C20, C18.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.cursor_helpers import open_real_graph_editor, real_clip
from tests.e2e.editor_helpers import activate, basic_audio_note, button_selector, open_editor
from tests.e2e.helpers import click_selector, trusted_pointer_to_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.persistent_undo_helpers import reset_persistent_undo_db
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_add_waits_for_the_edit import NEW, Window
from tests.e2e.test_check_media_workflow import check_media  # noqa: F401
from tests.e2e.test_editor_region_delete_workflow import _select
from tests.e2e.test_editor_voice_recording_comparison_workflow import (  # noqa: F401
    PANEL,
    _quit_and_keep_anki_open,
    finish,
    microphone,
    record_from,
    settle,
)
from tests.e2e.test_new_editor_workflow import SOURCES, a_moment, tone


def sounds(note: Any, ord_: int = 0) -> list[str]:
    return re.findall(r"\[sound:([^\]]+)\]", note.fields[ord_])


@pytest.fixture
def copied(anki_mw) -> Any:
    """An editor whose field has got a region as a second sound, and that sound's name."""
    source = real_clip(anki_mw)
    editor, parent, _token = open_real_graph_editor(anki_mw, source)
    _select(editor, 0.25, 0.5)
    trusted_pointer_to_selector(editor.web, button_selector("copy-selection"), click=True)
    wait_for_condition(lambda: len(sounds(editor.note)) == 2, timeout=10.0)
    word = sounds(editor.note)[1]
    wait_for_condition(lambda: word in anki_mw.col.get_note(editor.note.id).fields[0], timeout=5.0)
    yield editor, source.parent / word
    editor.set_note(None)
    parent.close()


def remove_again(editor: Any) -> None:
    trusted_click(editor, '[data-testid="sae-remove-copy-0"]')
    wait_for_condition(lambda: len(sounds(editor.note)) == 1, timeout=5.0)
    settle(1500)


def test_ankis_undo_brings_a_removed_copy_back_with_its_file(anki_mw, copied, monkeypatch) -> None:
    """Its file went to Anki's trash before: the card showed a sound that was gone."""
    editor, word = copied
    basic_audio_note(anki_mw, real_clip(anki_mw).name)  # else Anki takes the copy and its removal for one step
    remove_again(editor)
    assert word.exists()
    note_id = editor.note.id
    monkeypatch.setattr("aqt.operations.collection.tooltip", lambda *_a, **_k: None)  # else its window stays
    anki_mw.undo()
    wait_for_condition(lambda: word.name in anki_mw.col.get_note(note_id).fields[0], timeout=5.0)
    assert word.exists()


def test_check_media_finds_a_removed_copy(anki_mw, copied, check_media) -> None:  # noqa: F811
    editor, word = copied
    remove_again(editor)
    check_media()
    assert not word.exists()


def take_copied_and_edited(anki_mw, microphone) -> tuple[Any, Any, Path]:  # noqa: F811
    source = tone(anki_mw, "needed_take.wav")
    buttons = [*PANEL, "aqe:undo"]
    editor, parent, _ = open_real_graph_editor(
        anki_mw, Path(anki_mw.col.media.dir()) / source, visible_editor_buttons=buttons
    )
    activate(editor)
    record_from(editor, 0)
    finish(editor)
    take = microphone.path
    trusted_click(editor, '[data-testid="sae-attempt-copy-0"]')
    trusted_click(editor, '.sae-menu [data-sae-to="1"]')
    wait_for_condition(lambda: sounds(editor.note, 1) == [take.name], timeout=5.0)
    settle(1000)
    click_selector(editor.web, button_selector("slower", 1), timeout=5.0)
    wait_for_condition(lambda: sounds(editor.note, 1) not in ([], [take.name]), timeout=10.0)
    settle(1000)
    return editor, parent, take


def undo(editor: Any) -> None:
    click_selector(editor.web, button_selector("undo", 1), timeout=5.0)


def test_an_attempt_whose_copy_was_edited_stays_for_undo(anki_mw, microphone) -> None:  # noqa: F811
    editor, parent, take = take_copied_and_edited(anki_mw, microphone)
    try:
        trusted_click(editor, '[data-testid="sae-attempt-remove-0"]')
        settle(1500)
        assert take.exists()
        undo(editor)
        wait_for_condition(lambda: sounds(editor.note, 1) == [take.name], timeout=5.0)
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("where", ["here", "in a note that is not open"])
def test_recordings_of_the_last_note_stay_for_undo(anki_mw, microphone, where: str) -> None:  # noqa: F811
    """Settings can say that recordings go to the trash when the note is left, without a question."""
    reset_persistent_undo_db(anki_mw)
    editor, parent, take = take_copied_and_edited(anki_mw, microphone)
    note = editor.note
    configure(anki_mw, recordings_after_note="trash")
    try:
        editor.set_note(basic_audio_note(anki_mw, tone(anki_mw, "needed_next.wav")))
        settle(2000)
        assert take.exists()
        if where == "here":
            editor.set_note(anki_mw.col.get_note(note.id))
        else:
            editor.set_note(None)
            parent.close()
            editor, parent = open_editor(anki_mw, anki_mw.col.get_note(note.id))
        wait_for_js_condition(editor.web, f"!document.querySelector({button_selector('undo', 1)!r})?.disabled")
        settle(500)
        undo(editor)
        wait_for_condition(lambda: sounds(editor.note, 1) == [take.name], timeout=5.0)
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("edits", [1, 5])
@pytest.mark.parametrize("kind", ["classic", NEW])
def test_check_media_leaves_the_original_of_a_sound_in_an_add_window(
    anki_mw,
    check_media: Callable[[], str],  # noqa: F811
    kind: str,
    edits: int,
) -> None:
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw)
    media = Path(anki_mw.col.media.dir())
    names = [f"needed_add_{edits}.wav"]
    window = Window(anki_mw, kind, tone(anki_mw, names[0]))
    try:
        for _ in range(edits):
            click_selector(window.editor.web, button_selector("slower"), timeout=5.0)
            shown = wait_for_js_condition(
                window.editor.web, SOURCES, lambda now, old=names[-1]: len(now) == 1 and now != [old], timeout=10.0
            )
            names += shown
            a_moment(0.3)
        a_moment(1.0)
        (media / "nobody.wav").write_bytes(b"of no note")
        report = check_media()
        assert not (media / "nobody.wav").exists()
        left = [name for name in names if (media / name).exists()]
        assert left == (names if edits == 1 else [names[0], *names[-4:]])
        assert str(len(left) - 1) in report.splitlines()[0]
    finally:
        if not window.new:
            window.editor.set_note(None)
        window.window._close()


def test_edits_of_an_add_window_are_not_forgotten_when_the_user_stays(anki_mw, monkeypatch, check_media) -> None:  # noqa: F811
    """Anki asks whether to quit, the user presses Cancel, and adds the note after all: Undo is still there, and its
    file, too, whatever Check Media deletes before."""
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw)
    name = tone(anki_mw, "needed_quit.wav")
    window = Window(anki_mw, "classic", name)
    try:
        click_selector(window.editor.web, button_selector("slower"), timeout=5.0)
        wait_for_js_condition(window.editor.web, SOURCES, lambda now: len(now) == 1 and now != [name], timeout=10.0)
        a_moment()
        with monkeypatch.context() as held:
            _quit_and_keep_anki_open(anki_mw, held)
        a_moment()
        media = Path(anki_mw.col.media.dir())
        (media / "nobody.wav").write_bytes(b"of no note")
        check_media()
        assert ((media / "nobody.wav").exists(), (media / name).exists()) == (False, True)
        window.add()
        window.wait_for_note()
        note_id = anki_mw.col.db.scalar("select max(id) from notes")
        journal = import_runtime_addon_module(".runtime").persistent_undo()
        wait_for_condition(lambda: bool(journal.edits(media).get(note_id)), timeout=5.0, message="no Undo any more")
    finally:
        window.editor.set_note(None)
        window.window._close()
