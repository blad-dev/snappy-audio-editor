"""Anki's whole profile on a disk that is full: the note stays as it is, nothing half made stays, the user is told, and
once there is room again all goes on. Only where that disk is a small one of its own (`dev.py test-full-disk`): nobody's
real disk is filled."""

from __future__ import annotations

import errno
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PyQt6.QtTest import QTest

from tests.e2e.cursor_helpers import ffmpeg_convert, real_clip
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    open_editor,
    sound_filename,
    wait_for_generated_file,
    wait_for_single_controls,
)
from tests.e2e.helpers import wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click

SMALL = 400_000_000
STATUS = "document.querySelector('.sae-status')?.textContent ?? ''"
IDLE = "!document.querySelector('.sae-controls [data-sae-command=slower]').disabled"

UNDO = "!document.querySelector('.sae-controls [data-sae-command=undo]').disabled"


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
def test_after_an_undo_on_a_full_disk_the_note_and_its_history_agree(anki_mw, disk: Disk, edited) -> None:
    """Anki cannot store the note then, and does not try again. So the edit is still there, and can be undone."""
    editor, note, _media, first = edited
    disk.fill()
    trusted_click(editor, button_selector("undo"))
    wait_for_js_condition(editor.web, STATUS, bool)
    wait_for_js_condition(editor.web, IDLE, bool, timeout=15.0)
    QTest.qWait(1000)
    disk.free()
    editor.set_note(None)
    there = _front(anki_mw, note)
    assert there in (first, "full_disk.wav")
    editor.set_note(anki_mw.col.get_note(note.id))
    wait_for_single_controls(editor, there)
    if there == first:
        wait_for_js_condition(editor.web, UNDO, bool)
        trusted_click(editor, button_selector("undo"))
        wait_for_condition(lambda: _front(anki_mw, note) == "full_disk.wav", timeout=15.0)
