"""The slow computer (slow.py) is slow where it says so, in the order of things, and only while it is asked for."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.e2e import evidence, slow
from tests.e2e.conftest import ADDON_NUMERIC_ID
from tests.e2e.cursor_helpers import real_clip
from tests.e2e.editor_helpers import basic_audio_note, button_selector, open_editor, wait_for_single_controls
from tests.e2e.helpers import run_js, wait_for_condition, wait_for_js, wait_for_js_condition


@pytest.fixture
def media(anki_mw) -> Path:
    return Path(anki_mw.col.media.dir())


def test_the_same_seed_stalls_at_the_same_moments_whatever_the_others_do() -> None:
    one, same, other = slow.Computer(7, 0.25), slow.Computer(7, 0.25), slow.Computer(8, 0.25)
    first = [one.lasts("page") for _ in range(200)]
    second = [(same.lasts("disk"), same.lasts("page"))[1] for _ in range(200)]
    assert first == second != [other.lasts("page") for _ in range(200)]
    assert 20 <= sum(seconds > 0 for seconds in first) <= 80
    assert 0.15 < max(first) <= 0.7


def test_the_engine_is_late_for_a_user_who_goes_on_but_a_long_queue_is_not_held_up_each_time() -> None:
    assert max(slow.Computer(seed, 1.0).lasts("engine") for seed in range(20)) > 1.5
    computer = slow.Computer(1, 1.0)
    assert [computer.lasts("engine") > 0 for _ in range(150)] == [True] + [False] * 149


def test_an_edit_on_a_slow_computer_waits_for_each_of_them_and_is_right(anki_mw, media, monkeypatch) -> None:
    monkeypatch.setattr(slow, "BESIDE_MS", (20, 150))
    monkeypatch.setattr(slow, "LONG", 0.0)
    with monkeypatch.context() as another_test:  # leaves its original in the object, as some do
        another_test.setattr(anki_mw.col.media, "add_file", lambda path: path)
    clip = real_clip(anki_mw, name="slow_edit.ogg").name
    note = basic_audio_note(anki_mw, clip)
    with slow.computer(3, ADDON_NUMERIC_ID, chance=1.0) as computer:
        editor, window = open_editor(anki_mw, note)
        try:
            wait_for_single_controls(editor, clip)
            run_js(editor.web, f"document.querySelector({button_selector('slower')!r}).click()")
            wait_for_condition(lambda: clip not in editor.note.fields[0], timeout=20.0)
            new = editor.note.fields[0].partition("[sound:")[2].removesuffix("]")
            assert (media / new).is_file()
            told = evidence.collect("tests/e2e/test_x.py::test_slow", media.parent / "pictures")
        finally:
            window.close()
    assert {"page", "message", "job", "engine", "disk"} <= {what for _at, what, _seconds in computer.stalls}
    assert "slow computer: --slow 3" in told


def test_a_sound_tells_late_and_in_order(anki_mw, monkeypatch) -> None:
    monkeypatch.setattr(slow, "SHORT_MS", (200, 201))
    monkeypatch.setattr(slow, "LONG", 0.0)
    clip = real_clip(anki_mw, name="slow_sound.ogg").name
    with slow.computer(3, ADDON_NUMERIC_ID, chance=1.0):
        editor, window = open_editor(anki_mw, basic_audio_note(anki_mw, clip))
        try:
            wait_for_single_controls(editor, clip)
            run_js(
                editor.web,
                "window.told = []; { const audio = document.createElement('audio'); const start = performance.now();"
                " for (const name of ['pause', 'ended']) { audio.addEventListener(name, () =>"
                " told.push([name, performance.now() - start])); audio.dispatchEvent(new Event(name)); } }",
            )
            told = wait_for_js_condition(editor.web, "window.told", lambda each: each and len(each) == 2)
        finally:
            window.close()
    assert [name for name, _ms in told] == ["pause", "ended"]
    assert all(ms >= 199 for _name, ms in told)


def test_afterwards_the_computer_is_as_fast_as_before(anki_mw) -> None:
    clip = real_clip(anki_mw, name="slow_after.ogg").name
    with slow.computer(3, ADDON_NUMERIC_ID, chance=1.0) as computer:
        editor, window = open_editor(anki_mw, basic_audio_note(anki_mw, clip))
        wait_for_single_controls(editor, clip)
    try:
        before = len(computer.stalls)
        run_js(editor.web, "pycmd('snappy:x?'); window.over = true")
        assert wait_for_js(editor.web, "window.over") is True
        took = []
        for _ in range(5):  # GitHub's Macs can take 44 ms for one call by themselves
            started = time.monotonic()
            anki_mw.col.media.trash_files(["not there"])
            took.append(time.monotonic() - started)
        assert len(computer.stalls) == before and slow.now is None
        assert min(took) < 0.02, took
    finally:
        window.close()
