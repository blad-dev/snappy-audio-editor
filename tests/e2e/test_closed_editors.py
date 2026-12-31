"""What is left of an editor once its window is closed: nothing."""

from __future__ import annotations

import gc
import weakref

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

from tests.e2e.editor_helpers import basic_audio_note, open_editor, wait_for_single_controls
from tests.e2e.helpers import generate_tone, wait_for_condition


def _editor(anki_mw, tmp_path):
    source = tmp_path / "closed.mp3"
    generate_tone(source, 0.4)
    name = anki_mw.col.media.add_file(str(source))
    editor, window = open_editor(anki_mw, basic_audio_note(anki_mw, name))
    wait_for_single_controls(editor, name)
    return editor, window


def test_a_closed_editor_does_not_stay_in_memory(anki_mw, tmp_path) -> None:
    """Its shortcuts held its page, and the page the editor: each closed window stayed until Anki was closed."""
    editor, window = _editor(anki_mw, tmp_path)
    gone = weakref.ref(editor)
    window.close()
    del editor, window

    def freed() -> bool:
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        return gone() is None

    wait_for_condition(freed, timeout=12.0, message="the editor is still in memory")  # Anki holds a page for 5 s
