"""Anki's whole profile on a disk that is full: the note stays as it is, nothing half made stays, the user is told, and
once there is room again all goes on. Only where that disk is a small one of its own (`dev.py test-full-disk`): nobody's
real disk is filled."""

from __future__ import annotations

import errno
import shutil
from collections.abc import Iterator
from pathlib import Path

import aqt.editor
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from tests.e2e.cursor_helpers import ffmpeg_convert, real_clip
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    focused,
    open_editor,
    sound_filename,
    type_into_field,
    wait_for_generated_file,
    wait_for_single_controls,
)
from tests.e2e.helpers import wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_new_editor_workflow import into_the_tags, new_editor, with_a_tag  # noqa: F401

SMALL = 400_000_000
STATUS = "document.querySelector('.sae-status')?.textContent ?? ''"
IDLE = "!document.querySelector('.sae-controls [data-sae-command=slower]').disabled"

TRIED = 15  # seconds, for what is tried every two


class Disk:
    def __init__(self, folder: Path) -> None:
        self.ballast = folder / "ballast.bin"

    def fill(self) -> None:
        with self.ballast.open("wb", buffering=0) as file:
            for size in (1 << 20, 1 << 12, 1):
                try:
                    while file.write(b"x" * size) == size:
                        pass
                except OSError as error:
                    assert error.errno == errno.ENOSPC

    def free(self) -> None:
        self.ballast.unlink(missing_ok=True)


@pytest.fixture
def disk(anki_mw) -> Iterator[Disk]:
    media = Path(anki_mw.col.media.dir())
    if shutil.disk_usage(media).total > SMALL:
        pytest.skip("only with a small disk of its own (dev.py test-full-disk)")
    made = Disk(media.parent)
    yield made
    made.free()


@pytest.fixture
def edited(anki_mw, tmp_path_factory):
    """A note with a long sound that has been edited once, and its editor."""
    configure(anki_mw)
    media = Path(anki_mw.col.media.dir())
    ffmpeg_convert(real_clip(anki_mw), media / "full_disk.wav", "-ac", "2")
    note = basic_audio_note(anki_mw, "full_disk.wav")
    editor, parent = open_editor(anki_mw, note)
    wait_for_single_controls(editor, "full_disk.wav")
    trusted_click(editor, button_selector("slower"))
    first = wait_for_generated_file(note, media, "full_disk.wav")
    wait_for_single_controls(editor, first)
    wait_for_js_condition(editor.web, IDLE, bool)
    saved: list[bool] = []
    editor.call_after_note_saved(lambda: saved.append(True), keepFocus=True)
    wait_for_condition(lambda: bool(saved) and _front(anki_mw, note) == first, timeout=10.0)
    QTest.qWait(500)
    yield editor, note, media, first
    editor.set_note(None)
    parent.close()
    _close_messages()  # Anki has one for each save that failed


def _front(anki_mw, note) -> str:
    return sound_filename(anki_mw.col.get_note(note.id)["Front"])


def test_an_edit_changes_nothing_and_says_why(anki_mw, disk: Disk, edited) -> None:
    editor, note, media, first = edited
    before = {path.name: path.stat().st_size for path in media.iterdir()}
    disk.fill()
    trusted_click(editor, button_selector("slower"))
    wait_for_js_condition(
        editor.web, STATUS, lambda text: "The disk is full. Nothing was changed." in text, timeout=15.0
    )
    wait_for_js_condition(editor.web, IDLE, bool)
    assert _front(anki_mw, note) == first
    assert {path.name: path.stat().st_size for path in media.iterdir()} == before
    disk.free()
    trusted_click(editor, button_selector("slower"))
    wait_for_condition(lambda: _front(anki_mw, note) not in (first, "full_disk.wav"), timeout=15.0)


@pytest.mark.allow_error_log(r"persistent_undo: persistent undo failed")
def test_an_undo_is_stored_once_there_is_room(anki_mw, disk: Disk, edited) -> None:
    """Anki cannot store the note then, and does not try again. The history agrees with the note afterwards."""
    editor, note, _media, first = edited
    disk.fill()
    trusted_click(editor, button_selector("undo"))
    wait_for_js_condition(editor.web, STATUS, bool)
    wait_for_js_condition(editor.web, IDLE, bool, timeout=15.0)
    _told_and_closed()
    assert _front(anki_mw, note) == first
    disk.free()
    wait_for_condition(lambda: _front(anki_mw, note) == "full_disk.wav", timeout=TRIED)
    editor.set_note(None)
    editor.set_note(anki_mw.col.get_note(note.id))
    wait_for_single_controls(editor, "full_disk.wav")
    wait_for_js_condition(editor.web, IDLE, bool)
    trusted_click(editor, button_selector("slower"))
    wait_for_condition(lambda: _front(anki_mw, note) not in (first, "full_disk.wav"), timeout=15.0)


def _back(anki_mw, note) -> str:
    return anki_mw.col.get_note(note.id)["Back"]


def _messages() -> list[QMessageBox]:
    return [box for box in QApplication.topLevelWidgets() if isinstance(box, QMessageBox) and box.isVisible()]


def _close_messages() -> None:
    while boxes := _messages():
        for box in boxes:
            box.close()
        QTest.qWait(300)


def _told_and_closed() -> None:
    """Anki says in a window that it could not store the note. The user closes it."""
    wait_for_condition(lambda: bool(_messages()), timeout=10.0, message="Anki could store the note")
    _close_messages()


def _typed_on_a_full_disk(anki_mw, disk: Disk, editor, note) -> None:
    type_into_field(editor, "ty", 1)
    wait_for_condition(lambda: _back(anki_mw, note) == "ty", timeout=10.0)
    disk.fill()
    QTest.keyClicks(focused(), "ped")
    _told_and_closed()
    assert editor.note["Back"] == "typed"
    assert _back(anki_mw, note) == "ty"


def test_what_was_typed_is_stored_though_the_editor_shows_another_note(anki_mw, disk: Disk, edited) -> None:
    editor, note, _media, _first = edited
    other = basic_audio_note(anki_mw, "full_disk.wav")
    _typed_on_a_full_disk(anki_mw, disk, editor, note)
    editor.set_note(other)
    wait_for_single_controls(editor, "full_disk.wav")
    QTest.qWait(3000)  # it is tried in vain
    disk.free()
    wait_for_condition(lambda: _back(anki_mw, note) == "typed", timeout=TRIED)
    assert _back(anki_mw, other) == "Back"


@pytest.mark.parametrize("gone", [False, True], ids=["changed elsewhere", "deleted"])
def test_what_somebody_else_did_since_stays(anki_mw, disk: Disk, edited, gone: bool) -> None:
    editor, note, _media, _first = edited
    _typed_on_a_full_disk(anki_mw, disk, editor, note)
    editor.set_note(None)
    disk.free()
    if gone:
        anki_mw.col.remove_notes([note.id])
    else:
        theirs = anki_mw.col.get_note(note.id)
        theirs["Back"] = "theirs"
        anki_mw.col.update_note(theirs)
    QTest.qWait(TRIED * 1000 // 2)
    if gone:
        assert not anki_mw.col.db.scalar("select count() from notes where id = ?", note.id)
    else:
        assert _back(anki_mw, note) == "theirs"


@pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="this Anki has only the classic editor")
def test_a_text_and_a_tag_of_the_new_editor_are_stored_once_there_is_room(anki_mw, disk: Disk, new_editor) -> None:  # noqa: F811
    configure(anki_mw)
    name = "full_disk_new.wav"
    ffmpeg_convert(real_clip(anki_mw), Path(anki_mw.col.media.dir()) / name)
    note = with_a_tag(anki_mw, new_editor, name)
    wait_for_condition(lambda: _back(anki_mw, note) == "back", timeout=10.0)
    disk.fill()
    type_into_field(new_editor, "typed", 1)
    page = into_the_tags(new_editor)
    QTest.keyClicks(page, "noun")
    QTest.keyClick(page, Qt.Key.Key_Return)
    QTest.qWait(2000)
    assert _back(anki_mw, note) == "back", "the disk was not full"
    disk.free()
    wait_for_condition(lambda: _back(anki_mw, note) == "typed", timeout=TRIED)
    wait_for_condition(lambda: sorted(anki_mw.col.get_note(note.id).tags) == ["noun", "verb"], timeout=TRIED)
