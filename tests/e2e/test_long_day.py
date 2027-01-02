"""One Anki that stays open for a long working day: random users one after another, in window after window, thousands of
steps. At its end it holds no more than in the morning, and an edit takes no longer.

Only with ``SNAPPY_LONG_DAY_MINUTES`` (at night, nightly.yml). ``SNAPPY_RANDOM_SEEDS`` says with which user it begins.
What was measured is in e2e-artifacts/long-day-<first user>.txt, green or red.
"""

from __future__ import annotations

import faulthandler
import logging
import os
import shutil
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import aqt.editor
import pytest
from _pytest.faulthandler import fault_handler_stderr_fd_key
from PyQt6.QtCore import QEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from tests.e2e import evidence, long_day
from tests.e2e.conftest import ADDON_NUMERIC_ID, ROOT, import_runtime_addon_module
from tests.e2e.cursor_helpers import SPEECH, ffmpeg_convert
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    open_editor,
    sound_filename,
    wait_for_single_controls,
)
from tests.e2e.helpers import click_selector, wait_for_condition
from tests.e2e.test_editor_voice_recording_comparison_workflow import Microphone, dismiss_offer
from tests.e2e.test_random_user import CHECK_AFTER, FIRST, LEFT_OUT, STEPS, User

MINUTES = float(os.environ.get("SNAPPY_LONG_DAY_MINUTES", "0"))
ROUNDS = 3  # of new notes in one window, STEPS steps each
EDITS = 5  # timed at each look
REPORT = ROOT / "e2e-artifacts" / f"long-day-{FIRST}.txt"
FEWEST_LOOKS = 12  # fewer say nothing about growth
# How much more there may be at the end of the day than in the morning. The memory of Anki itself goes up and down by
# 200 MB, its open files by 18, and the engine keeps what it has loaded once; the rest stays the same (four users,
# 17 minutes each, 2026-12-31).
MOST = {
    "memory of Anki (MB)": 250,
    "memory of its pages (MB)": 60,
    "memory of the engine (MB)": 200,
    "open files of Anki": 20,
    "open files of the engine": 2,
    "threads of Anki": 5,
    "threads of Python": 2,
    "threads of the engine": 2,
    "processes": 1,
    "objects of the add-on": 20,
    "editors and pages": 2,
    "files left in the temporary folder": 0,
}
SLOWER = 1.5  # times, at most, that opening and an edit take at the end


def timed(anki_mw, name: str) -> tuple[float, float]:
    """Seconds until an editor shows a new note's toolbar, and from a click on Slower until the note has the sound."""
    opened, edited = [], []
    for index in range(EDITS):
        clip = Path(anki_mw.col.media.dir()) / f"{name}_{index}.ogg"
        shutil.copyfile(SPEECH, clip)
        note = basic_audio_note(anki_mw, clip.name)
        begun = time.perf_counter()
        editor, parent = open_editor(anki_mw, note)
        try:
            wait_for_single_controls(editor, clip.name)
            opened.append(time.perf_counter() - begun)
            begun = time.perf_counter()
            click_selector(editor.web, button_selector("slower"), timeout=5)
            wait_for_condition(lambda n=editor.note, c=clip.name: sound_filename(n["Front"]) != c, timeout=20.0)
            edited.append(time.perf_counter() - begun)
        finally:
            parent.close()
    return statistics.median(opened), statistics.median(edited)


def still_alive(config: pytest.Config) -> None:
    """pytest ends a test that takes ten minutes, for it may hang (pyproject.toml). Here that holds for each window."""
    longest = float(config.getini("faulthandler_timeout"))
    faulthandler.dump_traceback_later(longest, exit=True, file=config.stash[fault_handler_stderr_fd_key])


def lately(done: list[str]) -> str:
    """The user's last steps, and all that the pages' players did in the last seconds."""
    now = time.monotonic()
    heard = [f"{at - now:+.3f} {what}" for at, _who, what in evidence.STEPS if now - at < 15 and "audio " in what]
    return f"after {' | '.join(done[-7:])}" + "".join(f"\n        {each}" for each in heard[-40:])


def settle() -> None:
    """Closed windows are only marked: an event loop takes them away. Anki itself holds each page for 5 s more."""
    QTest.qWait(6000)
    for _ in range(3):
        QTest.qWait(300)
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.skipif(not MINUTES, reason="only with SNAPPY_LONG_DAY_MINUTES")
@pytest.mark.skipif(sys.platform != "linux", reason="its numbers come from /proc")
def test_a_long_day_leaves_nothing_behind(anki_mw, tmp_path, monkeypatch, caplog, request) -> None:
    caplog.set_level(logging.WARNING)
    ffmpeg_convert(SPEECH, tmp_path / "voice.wav", "-ac", "1")
    monkeypatch.setattr(import_runtime_addon_module(".recording"), "new_recorder", Microphone(tmp_path / "voice.wav"))
    monkeypatch.setattr(import_runtime_addon_module(".file_reveal"), "reveal", lambda path: None)
    runtime = import_runtime_addon_module(".runtime")
    every = import_runtime_addon_module(".toolbar").DEFAULT_EDITOR_BUTTON_MODES
    usual = {"visible_editor_buttons": [name for name in every if name not in LEFT_OUT]}
    config = {**runtime.config(), **usual}
    kinds = [False, True] if hasattr(aqt.editor, "NewEditor") else [False]
    looks: list[dict[str, float]] = []
    parts: list[Counter[str]] = []
    made: set[str] = set()
    engines: set[int] = set()
    seed, steps, begun = int(FIRST), 0, time.monotonic()
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(f"first user {seed}\n", encoding="utf-8")

    def report(line: str) -> None:
        with REPORT.open("a", encoding="utf-8") as out:
            out.write(line + "\n")

    left = long_day.Leftovers()
    while time.monotonic() - begun < MINUTES * 60 or len(looks) < FEWEST_LOOKS:
        for new in kinds:
            still_alive(request.config)
            runtime.save_config(dict(config))  # the user before has changed it
            user = User(anki_mw, seed, new=new)
            try:
                for turn in range(ROUNDS):
                    if turn:
                        user.go_on_with(f"random_{seed}_{turn}")
                    for step in range(1, STEPS + 1):
                        user.step()
                        steps += 1
                        left.watch(lambda done=user.done: lately(done))
                        if step % CHECK_AFTER == 0:
                            user.check()
                    errors = [
                        each.getMessage() + (f"\n{each.exc_text}" if each.exc_text else "")
                        for each in caplog.records
                        if each.levelno >= logging.ERROR and each.name.startswith(ADDON_NUMERIC_ID)
                    ]
                    assert not errors, f"{errors}\n{user.done[-14:]}"
                    caplog.clear()  # else the test itself is what grows
                    made |= {path.name for path in user.media.iterdir() if "__aqe_" in path.name}
            except BaseException:
                report(f"red: seed {seed}, {'new' if new else 'classic'}, step {steps}: {' | '.join(user.done)}")
                raise
            finally:
                user.parent.close()
                dismiss_offer()
                QTest.qWait(300)
                left.watch(lambda done=user.done: f"closed {lately(done)}")
            del user
            seed += 1
        runtime.save_config(dict(config))
        opened, edited = timed(anki_mw, f"timed_{seed}")
        left.watch(lambda: lately(["timed edits"]))
        settle()
        for each in left.tell():
            report(each)
        long_day.pages_collect_garbage(lambda: QTest.qWait(100))
        QTest.qWait(500)
        engine = runtime.client().process.pid
        engines.add(engine)
        numbers, made_of = long_day.look(engine, ADDON_NUMERIC_ID)
        numbers["files left in the temporary folder"] = len(list(runtime.output_dir().iterdir()))
        numbers["open a note (ms)"], numbers["edit (ms)"] = 1000 * opened, 1000 * edited
        looks.append(numbers)
        parts.append(made_of)
        minutes = (time.monotonic() - begun) / 60
        report(
            f"{minutes:.1f} min, {steps} steps, {len(made)} edited files: "
            + ", ".join(f"{name} {value:.0f}" for name, value in numbers.items())
        )

    grown = {name: long_day.growth([each[name] for each in looks]) for name in looks[0]}
    for name, value in grown.items():
        report(f"{name}: {value:+.1f}, from {looks[0][name]:.1f} to {looks[-1][name]:.1f}")
    middle = parts[int(len(parts) * long_day.WARM)]
    more = {name: count - middle[name] for name, count in parts[-1].items() if count > middle[name]}
    report(f"more of: {more}")
    wrong = [f"{name}: {grown[name]:+.1f}, at most {most}" for name, most in MOST.items() if grown[name] > most]
    for name in ("open a note (ms)", "edit (ms)"):
        early = long_day.usual([each[name] for each in looks])[0]
        if grown[name] > (SLOWER - 1) * early:
            wrong.append(f"{name}: {early:.0f} and then {early + grown[name]:.0f}")
    if len(engines) > 1:
        wrong.append(f"the engine was started {len(engines)} times")
    assert not wrong, f"after {steps} steps and {len(made)} edited files: {wrong}\nmore of: {more}\n{REPORT}"
