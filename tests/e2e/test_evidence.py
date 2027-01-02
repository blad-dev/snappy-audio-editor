"""What a failure tells of itself (evidence.py): on 2026-12-29 the page said "Downloading 0%", and the log "BAD"."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import aqt.editor
import aqt.mediasrv
import pytest
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QDialog

from tests.e2e import evidence
from tests.e2e.editor_helpers import (
    EditorTestParent,
    basic_audio_note,
    button_selector,
    editor_place,
    open_editor,
    wait_for_single_controls,
)
from tests.e2e.helpers import generate_tone, run_js, wait_for_condition, wait_for_js_condition


def _editor(anki_mw, tmp_path):
    source = tmp_path / "evidence.mp3"
    generate_tone(source, 0.4)
    name = anki_mw.col.media.add_file(str(source))
    editor, window = open_editor(anki_mw, basic_audio_note(anki_mw, name))
    wait_for_single_controls(editor, name)
    return editor, window, name


def _of_windows(folder) -> list[Path]:
    """GitHub's Macs take one of the whole screen, too."""
    return [path for path in folder.glob("*.png") if not path.name.endswith("-screen.png")]


def test_a_failure_tells_what_the_page_shows_and_what_was_said_last(anki_mw, tmp_path) -> None:
    editor, window, name = _editor(anki_mw, tmp_path)
    try:
        button = button_selector("slower")
        run_js(editor.web, f"document.querySelector({button!r}).disabled = true")
        wait_for_js_condition(editor.web, f"document.querySelector({button!r}).disabled")
        run_js(editor.web, "document.querySelector('.sae-status').textContent = 'Downloading 0%'; pycmd('snappy:x?')")
        run_js(editor.web, "1 + 1 /* what a test asks */", lambda _found: None)
        told = evidence.collect("tests/e2e/test_x.py::test_it[new/a]", tmp_path)
    finally:
        window.close()
    assert "Downloading 0%" in told and name in told
    assert "locked: slower" in told
    assert "engine: " in told
    assert "page -> Python: snappy:x?" in told
    assert "Python -> page: " in told
    assert "what a test asks" not in told
    (picture,) = _of_windows(tmp_path)
    assert picture.name in told and "/" not in picture.name and "[" not in picture.name
    assert 0 < QImage(str(picture)).width() <= evidence.WIDEST


def test_a_page_that_does_not_answer_is_told_and_waited_for_only_a_moment(anki_mw, tmp_path, monkeypatch) -> None:
    editor, window, _name = _editor(anki_mw, tmp_path)
    monkeypatch.setattr(evidence, "PATIENCE", 0.3)
    try:
        run_js(editor.web, "{ const end = Date.now() + 1500; while (Date.now() < end); }")
        told = evidence.collect("test_x", tmp_path)
        assert "no answer within 0.3 s" in told
        wait_for_js_condition(editor.web, "true")
    finally:
        window.close()


@pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="this Anki has no new editor")
def test_a_failure_tells_every_step_of_the_page_in_order_and_no_text_of_the_note(anki_mw, tmp_path) -> None:
    """2027-01-02: a text landed in the next note, and only a trial run on GitHub showed the wrong step."""
    note = basic_audio_note(anki_mw, "evidence_steps.mp3")
    parent = EditorTestParent()
    editor = aqt.editor.NewEditor(anki_mw, editor_place(parent), parent, editor_mode=aqt.editor.EditorMode.BROWSER)
    parent.editor = editor
    parent.show()
    try:
        editor.set_note(note)
        wait_for_js_condition(editor.web, f"getNoteInfo().id === '{note.id}' && !!window.__snappyN", timeout=15.0)
        run_js(editor.web, "fetch('/_anki/getMetaJson', {method: 'POST', signal: AbortSignal.abort()}).catch(() => 0)")
        run_js(editor.web, "{ const end = Date.now() + 400; while (Date.now() < end); } console.info('EVENT x')")
        run_js(editor.web, "document.dispatchEvent(new KeyboardEvent('keydown', {key: 'F13'}))")
        wait_for_condition(lambda: any("F13" in what for _at, _who, what in evidence.STEPS), timeout=5.0)
        steps = [what for _at, _who, what in evidence.STEPS]
        told = evidence.collect("test_x", tmp_path)
    finally:
        parent.close()
    size = "+".join(str(len(text)) for text in note.fields)
    assert any(step.startswith(f"loadNote {note.id}, ") for step in steps), steps
    for how in ("asks", "sent"):
        assert any(step.startswith(f"{how} getMetaJson #") and f"note {note.id}, {size} char" in step for step in steps)
    assert any(step.startswith("answer after ") and "sent getNote #" in step for step in steps), steps
    assert any(step.startswith("called off after ") for step in steps), steps
    assert "evidence_steps" not in "".join(steps)
    lines = [line for line in told.splitlines() if " s page: " in line or " s page -> Python: " in line]
    times = [float(line.partition(" s ")[0]) for line in lines]
    assert times == sorted(times) and len(times) > 20
    assert " s page: loadNote " in told and " s page -> Python: " in told


@pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="this Anki has no new editor")
def test_a_page_that_does_not_come_is_told_with_what_the_server_does(anki_mw, tmp_path, monkeypatch) -> None:
    """2026-12-31, once on GitHub: Anki's page stayed empty for 15 s, and the report said "no page is shown"."""
    over = threading.Event()
    before = aqt.mediasrv.app.before_request_funcs
    monkeypatch.setitem(before, None, [lambda: over.wait(20) and None, *before.get(None, [])])
    window = EditorTestParent()
    place = editor_place(window)
    window.show()
    window.editor = aqt.editor.NewEditor(anki_mw, place, window, editor_mode=aqt.editor.EditorMode.BROWSER)
    try:
        busy = anki_mw.mediaServer.server.task_dispatcher
        wait_for_condition(lambda: busy.active_count > 0, timeout=10.0, message="the page is not asked for")
        told = evidence.collect("test_x", tmp_path)
        assert "not shown yet, " in told and "wanted: /editor" in told
        assert "of 4 threads busy" in told and "Anki's server: 0" not in told
        over.set()
        wait_for_js_condition(window.editor.web, "true", timeout=15.0)
    finally:
        over.set()
        window.close()


def test_what_goes_wrong_while_it_looks_hides_no_failure(monkeypatch, tmp_path) -> None:
    def broken() -> list[str]:
        raise RuntimeError("no such thing")

    monkeypatch.setattr(evidence, "_engine", broken)
    told = evidence.collect("test_x", tmp_path)
    assert "engine: not known, RuntimeError: no such thing" in told


def test_a_scenario_that_cleans_up_after_itself_is_seen_before_it_does(anki_mw, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(evidence, "FOLDER", tmp_path)
    editor, window, name = _editor(anki_mw, tmp_path)
    failure = None
    try:
        try:
            raise AssertionError("it fails here")
        finally:
            failure = sys.exception()
            editor.set_note(None)
            window.close()
    except AssertionError:
        pass
    told = evidence.told("test_x", failure)
    assert name in told and "toolbar " in told
    assert len(_of_windows(tmp_path)) == 1
    assert "toolbar " not in evidence.told("test_x", failure)  # once; now the page is gone


def test_what_a_scenario_expects_or_a_helper_deals_with_is_no_failure(anki_mw, tmp_path, monkeypatch) -> None:
    looked: list[str] = []
    monkeypatch.setattr(evidence, "collect", lambda test, _folder: looked.append(test) or "")
    editor, window, _name = _editor(anki_mw, tmp_path)

    def deals_with_it() -> None:
        try:
            raise TimeoutError
        except TimeoutError:
            run_js(editor.web, "1")

    deals_with_it()
    with pytest.raises(TimeoutError):
        wait_for_js_condition(editor.web, "false", timeout=0.1)
    run_js(editor.web, "1")
    window.close()
    assert not looked


def test_a_window_that_an_earlier_scenario_left_is_named_with_that_scenario(anki_mw, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(evidence, "_left", [])
    window = QDialog(anki_mw)
    window.show()
    try:
        evidence.remember("test_x.py::test_left_it")
        evidence.remember("test_x.py::test_between")
        told = evidence.collect("test_x.py::test_fails", tmp_path)
        assert "LEFT OPEN by test_x.py::test_left_it: QDialog" in told and "test_between" not in told
        assert "LEFT OPEN" not in evidence.collect("test_x.py::test_left_it", tmp_path)
    finally:
        window.close()
    evidence.remember("test_x.py::test_later")
    assert "LEFT OPEN" not in evidence.collect("test_x.py::test_fails", tmp_path)


def test_a_failure_says_that_anki_was_storing_something_and_what(anki_mw, tmp_path) -> None:
    """GitHub's Mac, 2027-01-01: Anki's timers waited for 10 s, and nothing said for what."""
    begun, stored = threading.Event(), threading.Event()

    def storing_for_long() -> None:
        begun.set()
        stored.wait(20.0)

    anki_mw.taskman.with_progress(storing_for_long)
    try:
        assert begun.wait(10.0)
        told = evidence.collect("test_x", tmp_path)
    finally:
        stored.set()
        wait_for_condition(lambda: not anki_mw.progress.busy(), timeout=5.0)
    assert "Anki is busy since " in told
    assert "storing_for_long" in told
    assert "Anki is busy" not in evidence.collect("test_x", tmp_path)


def test_this_anki_never_goes_online_by_itself(anki_mw, monkeypatch) -> None:
    """Two red runs on GitHub's Mac, 2027-01-01: Anki asked for updates of its add-ons, and stored no note for 23 s."""
    assert not anki_mw.pm.check_for_updates()
    asked, answers = [], []
    monkeypatch.setattr(anki_mw, "check_for_addon_updates", lambda **_kwargs: asked.append(True))
    anki_mw.maybe_check_for_addon_updates(answers.append)
    assert (asked, answers) == ([], [[]])
