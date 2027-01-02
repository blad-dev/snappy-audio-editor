"""An engine that hangs: Anki stays usable, the edit can be stopped, and after a while the engine is replaced (C68)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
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


# Prints when it was not woken in time, though it only sleeps: then the machine stood still, not we.
BYSTANDER = """
import time
print("ready", flush=True)
begun = last = time.monotonic()
while last - begun < 60:  # also when the test ends early
    time.sleep(0.01)
    now = time.monotonic()
    if now - last > 0.05: print(last, now, flush=True)
    last = now
"""


class LongestWait:
    """How long the main thread did nothing for the user at a stretch. Not counted is what a process that has nothing to
    do with us stood still for at the same time: GitHub's Macs pause now and then, once for 0.73 s."""

    def __init__(self) -> None:
        self.gaps: list[tuple[float, float]] = []
        self.pauses: list[tuple[float, float]] = []
        self.bystander = subprocess.Popen(
            [sys.executable, "-I", "-c", BYSTANDER], stdout=subprocess.PIPE, text=True, bufsize=1
        )
        assert self.bystander.stdout is not None
        self.bystander.stdout.readline()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        self.last = time.monotonic()
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(10)

    def read(self) -> None:
        assert self.bystander.stdout is not None
        for line in self.bystander.stdout:
            start, end = map(float, line.split())
            self.pauses.append((start, end))

    def tick(self) -> None:
        now = time.monotonic()
        self.gaps.append((self.last, now))
        self.last = now

    def worst(self) -> float:
        self.timer.stop()
        time.sleep(0.05)  # the last pause is told once it is over
        self.bystander.kill()
        self.bystander.wait()
        self.reader.join()
        return max(
            end - start - sum(max(0.0, min(end, b) - max(start, a)) for a, b in self.pauses) for start, end in self.gaps
        )


@pytest.mark.own_speed
def test_what_holds_us_up_is_told_from_a_pause_of_the_machine(anki_mw) -> None:
    told = []
    for _ in range(4):  # a Mac of GitHub may pause meanwhile, which is rightly not counted: once for 1.6 s of the 2
        waited = LongestWait()
        QTest.qWait(50)
        time.sleep(2.0)
        QTest.qWait(50)
        told.append((waited.worst(), sum(end - start for start, end in waited.pauses)))
        if told[-1][0] > 0.5:
            break
        assert told[-1][1] > 1, told  # else it is not the machine that has paused
    assert 0.5 < told[-1][0] < 5, told

    waited = LongestWait()
    QTest.qWait(50)
    both = f"{os.getpid()} {waited.bystander.pid}"
    subprocess.Popen(["/bin/sh", "-c", f"kill -STOP {both}; sleep 0.7; kill -CONT {both}"])
    QTest.qWait(900)
    assert max(end - start for start, end in waited.gaps) > 0.5
    assert waited.worst() < 0.5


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


@pytest.mark.own_speed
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
        wait_for_condition(lambda: editor.currentField == 1, timeout=5.0)
        QTest.keyClicks(focused(), "typed")
        wait_for_status(editor, "did not respond", timeout=8.0)
        assert "hangs.wav" in note["Front"] and "__aqe_" not in note["Front"]
        wait_for_condition(lambda: "typed" in note["Back"], timeout=5.0, message="what was typed is gone")
        wait_for_condition(lambda: client.process not in (None, frozen) and client.state == "ready", timeout=10.0)

        click_selector(editor.web, button_selector("faster"), timeout=5.0)
        wait_for_generated_file(note, media_dir, "hangs.wav")
        assert waited.worst() < 0.5
    finally:
        editor.set_note(None)
        parent.close()
