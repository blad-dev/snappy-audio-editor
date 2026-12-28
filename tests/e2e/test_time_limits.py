"""An engine that hangs: Anki stays usable, the edit can be stopped, and after a while the engine is replaced (C68)."""

from __future__ import annotations

import os
import signal
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import (
    activate,
    basic_audio_note,
    button_selector,
    focused,
    open_editor,
    wait_for_generated_file,
)
from tests.e2e.helpers import click_selector, generate_tone, run_js, wait_for_condition
from tests.e2e.playback_helpers import configure
from tests.e2e.test_editor_convert_workflow import wait_for_status

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot freeze a program from outside")
STOP = '[data-testid="sae-stop-0"]'


class LongestWait:
    """How long the main thread did nothing for the user at a stretch."""

    def __init__(self) -> None:
        self.worst, self.last = 0.0, time.monotonic()
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(10)

    def tick(self) -> None:
        now = time.monotonic()
        self.worst, self.last = max(self.worst, now - self.last), now


@pytest.fixture
def client(anki_mw, monkeypatch) -> Iterator[Any]:
    """The add-on's engine, started again with 2 seconds instead of 30."""
    client = import_runtime_addon_module(".runtime").client()
    client.start()
    wait_for_condition(lambda: client.state == "ready", timeout=20.0)
    monkeypatch.setattr(client, "_silent_seconds", 2.0)
    restart(client)
    yield client
    monkeypatch.undo()
    restart(client)


def restart(client: Any) -> None:
    before = client.process
    client._restarts.clear()  # five in a minute are too many
    if before is not None:
        before.kill()
    wait_for_condition(lambda: client.process not in (None, before) and client.state == "ready", timeout=20.0)


def test_the_user_goes_on_and_the_engine_comes_back(anki_mw, client) -> None:
    media_dir = Path(anki_mw.col.media.dir())
    generate_tone(media_dir / "hangs.wav", 1.0)
    note = basic_audio_note(anki_mw, "hangs.wav")
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        activate(editor)
        frozen = client.process
        os.kill(frozen.pid, signal.SIGSTOP)
        waited = LongestWait()

        # Stopped by hand: at once, and nothing is left of it.
        click_selector(editor.web, button_selector("faster"), timeout=5.0)  # no pointer has reached the toolbar
        click_selector(editor.web, STOP, timeout=1.9)
        wait_for_status(editor, "Stopped. The note is as it was.")
        assert client.process is frozen

        # By itself: meanwhile the user types, and then hears what happened.
        click_selector(editor.web, button_selector("faster"), timeout=5.0)
        run_js(editor.web, "focusField(1)")
        QTest.qWait(300)
        QTest.keyClicks(focused(), "typed")
        wait_for_status(editor, "did not respond", timeout=8.0)
        assert "hangs.wav" in note["Front"] and "__aqe_" not in note["Front"]
        wait_for_condition(lambda: "typed" in note["Back"], timeout=5.0, message="what was typed is gone")
        wait_for_condition(lambda: client.process not in (None, frozen) and client.state == "ready", timeout=10.0)

        click_selector(editor.web, button_selector("faster"), timeout=5.0)
        wait_for_generated_file(note, media_dir, "hangs.wav")
        assert waited.worst < 0.5
    finally:
        editor.set_note(None)
        parent.close()
