"""Anki's Tools, Check Media deletes what no note uses. The original of an edited sound and its last versions stay, and
Undo reaches them (SPEC C72)."""

from __future__ import annotations

from pathlib import Path

import pytest
from aqt.mediacheck import check_media_db
from aqt.qt import QDialog, QPlainTextEdit, QPushButton
from aqt.utils import tr

from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    click_and_wait_for_new_file,
    open_editor,
    sound_filename,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, generate_tone, wait_for_condition
from tests.e2e.persistent_undo_helpers import as_after_a_move, reset_persistent_undo_db
from tests.e2e.playback_helpers import configure
from tests.e2e.test_editor_persistent_undo_workflow import wait_for_history_button

EDITS = 6


@pytest.fixture
def versions(anki_mw):
    """A note whose sound was edited six times, with no editor open; its files from the original to the one shown."""
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw)
    media = Path(anki_mw.col.media.dir())
    names = ["check_media.wav"]
    generate_tone(media / names[0], 2.0)
    note = basic_audio_note(anki_mw, names[0])
    editor, parent = open_editor(anki_mw, note)
    try:
        for turn in range(EDITS):
            wait_for_single_controls(editor, names[-1])
            command = "volume-down" if turn % 2 else "volume-up"
            names.append(click_and_wait_for_new_file(editor, note, media, command, names[-1]))
        saved: list[bool] = []
        editor.call_after_note_saved(lambda: saved.append(True))
        wait_for_condition(lambda: bool(saved) and _stored(anki_mw, note.id) == names[-1])
    finally:
        editor.set_note(None)
        parent.close()
    (media / "nobody.wav").write_bytes(b"of no note")
    return note.id, media, names


def _stored(anki_mw, note_id: int) -> str:
    return sound_filename(anki_mw.col.get_note(note_id).fields[0])


@pytest.fixture
def check_media(anki_mw, monkeypatch):
    """Check Media as a user does it: read the report, Delete Unused, Yes. It says what the report said."""
    said: list[str] = []
    deleted: list[str] = []

    def answer(dialog: QDialog) -> int:
        report = dialog.findChild(QPlainTextEdit)
        assert report is not None
        said.append(report.toPlainText())
        wanted = tr.media_check_delete_unused().replace("&", "")
        (button,) = [each for each in dialog.findChildren(QPushButton) if each.text().replace("&", "") == wanted]
        button.click()
        return 0

    monkeypatch.setattr(QDialog, "exec", answer)
    monkeypatch.setattr("aqt.mediacheck.askUser", lambda *_args, **_more: True)
    monkeypatch.setattr("aqt.mediacheck.tooltip", deleted.append)  # what it says when it is done

    def check() -> str:
        check_media_db(anki_mw)
        wait_for_condition(lambda: bool(deleted) and not anki_mw.progress.busy(), timeout=20.0)
        assert not (Path(anki_mw.col.media.dir()) / "nobody.wav").exists()
        return said[-1]

    return check


def test_the_original_and_the_last_versions_stay_and_undo_reaches_them(anki_mw, versions, check_media) -> None:
    note_id, media, names = versions
    report = check_media()
    assert "Snappy Audio Editor" in report.splitlines()[0] and "4" in report.splitlines()[0]
    assert [name for name in names if (media / name).exists()] == [names[0], *names[-4:]]
    editor, parent = open_editor(anki_mw, anki_mw.col.get_note(note_id))
    try:
        back = [names[-2], names[-3], names[-4], names[0]]
        for command, wanted in (("undo", back), ("redo", [*back[-2::-1], names[-1]])):
            for name in wanted:
                wait_for_history_button(editor, command, disabled=False)
                click_selector(editor.web, button_selector(command), timeout=5.0)
                wait_for_condition(lambda name=name: _stored(anki_mw, note_id) == name, timeout=10.0, message=name)
            wait_for_history_button(editor, command, disabled=True)
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize(
    ("config", "stay"),
    [({"check_media_keeps_versions": 0}, 1), ({"check_media_keeps_originals": False}, 0)],
    ids=["only the original", "turned off"],
)
def test_the_user_says_how_much_stays(anki_mw, versions, check_media, config, stay: int) -> None:
    _note_id, media, names = versions
    configure(anki_mw, **config)
    report = check_media()
    assert ("Snappy Audio Editor" in report) is bool(stay)
    assert [name for name in names if (media / name).exists()] == [*names[:stay], names[-1]]


def test_the_original_stays_after_ankis_folder_was_moved(anki_mw, versions, check_media) -> None:
    _note_id, media, names = versions
    as_after_a_move(anki_mw)
    check_media()
    assert [name for name in names if (media / name).exists()] == [names[0], *names[-4:]]


def test_nothing_is_kept_for_a_note_that_was_deleted(anki_mw, versions, check_media) -> None:
    note_id, media, names = versions
    anki_mw.col.remove_notes([note_id])
    check_media()
    assert not [name for name in names if (media / name).exists()]


def test_an_open_editor_goes_on_to_the_original_too(anki_mw, check_media) -> None:
    """Its own history still names the versions that Check Media has deleted meanwhile."""
    reset_persistent_undo_db(anki_mw)
    configure(anki_mw, check_media_keeps_versions=0)
    media = Path(anki_mw.col.media.dir())
    generate_tone(media / "check_open.wav", 2.0)
    (media / "nobody.wav").write_bytes(b"of no note")
    note = basic_audio_note(anki_mw, "check_open.wav")
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, "check_open.wav")
        first = click_and_wait_for_new_file(editor, note, media, "volume-up", "check_open.wav")
        wait_for_single_controls(editor, first)
        second = click_and_wait_for_new_file(editor, note, media, "volume-up", first)
        wait_for_single_controls(editor, second)
        check_media()
        wait_for_condition(lambda: not (media / first).exists(), timeout=10.0)
        click_selector(editor.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(lambda: sound_filename(note.fields[0]) == "check_open.wav", timeout=10.0)
    finally:
        editor.set_note(None)
        parent.close()
