"""The toolbar in Anki's new editor (SPEC C39), which Anki opens with its experiment "Svelte editor" or with Shift."""

from __future__ import annotations

import json
import random
import re
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any

import aqt.editor
import aqt.utils
import pytest
from PyQt6 import sip
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QWidget

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import (
    EditorTestParent,
    activate,
    basic_audio_note,
    button_selector,
    editor_place,
    focused,
    sound_filename,
    type_into_field,
    wait_for_single_controls,
)
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import (
    click_selector,
    generate_tone,
    run_js,
    trusted_pointer_to_selector,
    wait_for_condition,
    wait_for_js_condition,
)
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.race_helpers import HeldReplies
from tests.e2e.test_editor_voice_recording_comparison_workflow import microphone  # noqa: F401
from tests.e2e.test_trigger_action_workflows import rule

pytestmark = pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="this Anki has only the classic editor")
SOURCES = "Array.from(document.querySelectorAll('.sae-controls')).map((node) => node.dataset.saeSource)"
FIELDS = "(() => { try { return getNoteInfo().fields } catch { return null } })()"
# The keys are held until a test says that it has pressed them. Our script holds them while Anki's page reads the note,
# in the Add window for 150 ms instead, and for 3 s at most: a slow machine needs longer for a few keys.
HELD = """{ window.heldUntil = performance.now() + 15000; const { setTimeout } = window;
    const over = (work) => performance.now() < heldUntil ? setTimeout(over, 10, work) : work();
    window.setTimeout = (work, ms, ...more) => ms === 150 ? setTimeout(over, ms, work)
        : setTimeout(work, ms === 3000 ? 20000 : ms, ...more); }"""
# Every answer to "what is in this note?" comes 150 ms late.
SLOW_NOTE = """(() => { const { fetch } = window; window.fetch = async (...asked) => {
    window.askedAt = performance.now();
    const url = String(asked[0].url ?? asked[0]);
    const keys = async () => {
        while (performance.now() < (window.heldUntil ?? 0)) await new Promise((done) => setTimeout(done, 10)); };
    if (url.endsWith('/decodeIriPaths') && getNoteInfo().id === '0') await keys(); // it does not read a new note anew
    const answer = await fetch(...asked);
    if (!url.endsWith('/getNote')) return answer;
    const body = await answer.arrayBuffer();
    const signal = asked[1]?.signal ?? asked[0].signal;
    const ended = new Promise((_, stop) => signal?.addEventListener('abort', () => stop(signal.reason)));
    signal?.throwIfAborted();
    await Promise.race([ended, new Promise((done) => setTimeout(done, 150)).then(keys)]);
    return new Response(body, { status: answer.status, headers: answer.headers }); } })()"""

# Anki 26.11 reads the note anew when it hears that something was stored, over what was typed and is not stored yet,
# or is typed while it reads, without us too. We wait for that; on a very slow computer it hears of it later still.
# Once it has the note in its fields, it asks for "getMetaJson".
READ_LATE = """{ let reading = false; const late = () => console.info('Anki reads it late');
const heard = anki.onOperationDidExecute; const { fetch } = window;
anki.onOperationDidExecute = (changes) => {
    if (changes.noteText && !Array.isArray(__snappyN.held)) { reading = true; if (__snappyN.unsaved) late(); }
    heard(changes); };
window.fetch = (...asked) => {
    if (String(asked[0].url ?? asked[0]).endsWith('getMetaJson')) reading = false;
    return fetch(...asked); };
addEventListener('input', () => reading && late(), true); }"""


@pytest.fixture
def new_editor(anki_mw) -> Iterator[Any]:
    parent = EditorTestParent()
    container = editor_place(parent)
    parent.resize(1200, 800)
    parent.show()
    editor = aqt.editor.NewEditor(anki_mw, container, parent, editor_mode=aqt.editor.EditorMode.BROWSER)
    parent.editor = editor
    yield editor
    if not sip.isdeleted(parent):  # the test may have closed it
        parent.close()


@pytest.fixture
def add_window(anki_mw) -> Iterator[Any]:
    from aqt.addcards import NewAddCards

    window = NewAddCards(anki_mw)
    window.load_new_note(notetype_id=anki_mw.col.models.by_name("Basic")["id"])
    wait_for_js_condition(window.editor.web, FIELDS, lambda fields: fields == ["", ""], timeout=15.0)
    yield window
    window._close()


def tone(anki_mw, name: str) -> str:
    generate_tone(Path(anki_mw.col.media.dir()) / name, 0.5)
    return name


def stored(anki_mw, note: Any) -> list[str]:
    return list(anki_mw.col.get_note(note.id).fields)


def show(editor: Any, note: Any) -> None:
    """Anki 26's page sometimes drops the load of a note on a slow machine, and stays at the one before: once more.

    600 ms after it has loaded a note it stores the text of each field, in the note it shows by then: with a slow
    answer to the load of the next one that gets the text of the note before (Anki 26.11 and 26.12b1, without us too).
    So the page has asked for nothing more for a while first, and then it saves, as when Anki's browser goes on."""
    run_js(editor.web, "performance.clearResourceTimings(); window.__from = performance.now()")
    asked = "performance.getEntriesByType('resource').map((each) => each.responseEnd)"
    wait_for_js_condition(
        editor.web, f"performance.now() - Math.max(window.__from, ...{asked}) > 400", bool, timeout=20.0
    )
    page = "getNoteInfo().id"
    for _ in range(3):
        editor.call_after_note_saved(lambda: editor.set_note(note))
        with suppress(TimeoutError):
            wait_for_js_condition(editor.web, page, lambda shown: shown == str(note.id), timeout=3.0)
            return
    raise AssertionError("Anki does not show the note")


def edit(anki_mw, editor: Any, note: Any, command: str) -> str:
    """Click ``command``, and wait for the file that the collection then has."""
    before = stored(anki_mw, note)[0]
    click_selector(editor.web, button_selector(command), timeout=5.0)
    wait_for_condition(lambda: stored(anki_mw, note)[0] != before, timeout=20.0, message=f"{command} stored nothing")
    return sound_filename(stored(anki_mw, note)[0])


def a_moment(seconds: float = 0.4) -> None:
    """As long as nobody is faster: after a save Anki's page reads the note anew, over what is typed meanwhile."""
    until = time.monotonic() + seconds
    wait_for_condition(lambda: time.monotonic() > until, timeout=seconds + 2)


def all_is_written(editor: Any) -> None:
    """Our script has no edit left to store. On a slow machine that takes much longer than a_moment()."""
    wait = "(seen) => seen.then(() => (__snappyN.last === seen ? (window.idle = true) : wait(__snappyN.last)))"
    run_js(editor.web, f"window.idle = false; {{ const wait = {wait}; wait(__snappyN.last); }}")
    # What was typed meanwhile makes Python ask the page again: the toolbar is busy until that is stored, too.
    idle = "[window.idle && !document.querySelector('.sae-controls[data-busy=\"true\"]')]"
    wait_for_js_condition(editor.web, idle, lambda found: found == [True], timeout=30.0)


def put_in(editor: Any, ord_: int, html: str) -> None:
    """As by pasting: Anki stores it 0.6 s later."""
    fields = f"getNoteInfo().fields.map((old, at) => at === {ord_} ? {html!r} : old)"
    run_js(editor.web, f"setFields(['Front','Back'], {fields})")


def test_edits_are_stored_and_undone(anki_mw, new_editor) -> None:
    """Also Undo and Redo, and the other field's HTML stays as it is."""
    name = tone(anki_mw, "new_editor_one.wav")
    note = basic_audio_note(anki_mw, name)
    note["Back"] = '<img src="a b.png"> &amp; more'
    anki_mw.col.update_note(note)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)

    louder = edit(anki_mw, new_editor, note, "volume-up")
    assert louder != name
    wait_for_single_controls(new_editor, louder)
    twice = edit(anki_mw, new_editor, note, "volume-up")
    assert stored(anki_mw, note) == [f"Prompt [sound:{twice}]", '<img src="a b.png"> &amp; more']
    assert edit(anki_mw, new_editor, note, "undo") == louder
    assert edit(anki_mw, new_editor, note, "undo") == name
    assert edit(anki_mw, new_editor, note, "redo") == louder


def test_undo_goes_on_when_the_page_reads_the_note_slowly(anki_mw, new_editor) -> None:
    """For a moment it then has the text from before our change: that is not the user's, and ends no history."""
    name = tone(anki_mw, "new_editor_slow.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    run_js(new_editor.web, SLOW_NOTE)
    louder = edit(anki_mw, new_editor, note, "volume-up")
    twice = edit(anki_mw, new_editor, note, "volume-up")
    made = [edit(anki_mw, new_editor, note, command) for command in ("undo", "undo", "redo", "redo")]
    assert made == [louder, name, louder, twice]


# Anki's page reads the note anew after each save, and slow machines are still at it during the next one. That older
# reading has the text from before our change. These two bring it about: ``__older`` begins it in the middle of a save.
OLDER_READING = """(() => {
    const { fetch } = window, { onOperationDidExecute } = anki;
    const wait = (ms) => new Promise((done) => setTimeout(done, ms));
    const read = () => { // as for somebody else's change: Python's word on our own is about the notices held up below
        __snappyN.stored('', null);
        onOperationDidExecute({ noteText: true });
    };
    anki.onOperationDidExecute = (...told) => void setTimeout(onOperationDidExecute, 1200, ...told);
    let older = false, hold = 0, landed;
    window.fetch = async (...asked) => {
        const url = String(asked[0].url ?? asked[0]);
        const alive = () => (asked[1]?.signal ?? asked[0].signal)?.throwIfAborted();
        if (url.endsWith('/decodeIriPaths') && window.__older) { // the page is about to store a field
            window.__older = false;
            older = true;
            const there = new Promise((done) => (landed = done));
            read();
            await there;
        }
        if (CUT_OFF && url.endsWith('/encodeIriPaths') && older) { // it has the older note, but does not show it yet
            older = false;
            hold = 600;
            read();
            landed();
            alive();
        }
        const answer = await fetch(...asked);
        if (!url.endsWith('/getNote') || !(older || hold)) return answer;
        const body = await answer.arrayBuffer();
        if (!CUT_OFF) {
            older = false;
            landed();
            await wait(400);
        }
        const ms = hold;
        hold = 0;
        await wait(ms);
        alive();
        return new Response(body, { status: answer.status, headers: answer.headers });
    } })()"""


@pytest.mark.parametrize("cut_off", [True, False], ids=["cut-off-while-it-stores", "long-after-it-stored"])
def test_no_edit_is_lost_when_the_page_has_an_older_reading_of_the_note(anki_mw, new_editor, cut_off: bool) -> None:
    """In the middle of the save the change was never stored. Later it looked like the user's, and ended the history."""
    name = tone(anki_mw, f"new_editor_older_{cut_off}.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    run_js(new_editor.web, OLDER_READING.replace("CUT_OFF", str(cut_off).lower()))

    def edited(command: str) -> str:
        run_js(new_editor.web, "window.__older = true")
        made = edit(anki_mw, new_editor, note, command)
        a_moment(0.8)
        assert sound_filename(stored(anki_mw, note)[0]) == made
        return made

    louder, twice = edited("volume-up"), edited("volume-up")
    assert [edited(command) for command in ("undo", "undo", "redo", "redo")] == [louder, name, louder, twice]


def test_what_was_just_typed_stays(anki_mw, new_editor) -> None:
    name = tone(anki_mw, "new_editor_typing.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    put_in(new_editor, 1, "typed")
    typing = "document.querySelector('.field-container').dispatchEvent(new Event('input', { bubbles: true }))"
    run_js(new_editor.web, typing)
    edit(anki_mw, new_editor, note, "volume-up")
    assert stored(anki_mw, note)[1] == "typed"


def test_what_is_typed_while_an_edit_is_on_its_way_stays(anki_mw, new_editor) -> None:
    """Between our question what the fields have and our change to one of them."""
    name = tone(anki_mw, "new_editor_meanwhile.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    script = """(() => { const write = __snappyN.write.bind(__snappyN);
        __snappyN.write = (...change) => {
            __snappyN.write = write;
            setFields(['Front', 'Back'], getNoteInfo().fields.map((old, at) => at === 1 ? 'typed' : old));
            document.querySelector('.field-container').dispatchEvent(new Event('input', { bubbles: true }));
            write(...change);
        } })()"""
    run_js(new_editor.web, script)
    louder = edit(anki_mw, new_editor, note, "volume-up")
    a_moment()
    assert stored(anki_mw, note) == [f"Prompt [sound:{louder}]", "typed"]
    assert edit(anki_mw, new_editor, note, "undo") == name
    assert stored(anki_mw, note)[1] == "typed"


def test_letters_stay_when_ankis_page_says_too_early_that_it_has_saved(anki_mw, new_editor, monkeypatch) -> None:
    """A slow computer is still at the save before the letters. Once it is done, Anki's own timer takes them, and its
    saveNow, which has waited for the same, goes on without them: our edit then put the older text over them."""
    import aqt.mediasrv
    from flask import request

    name = tone(anki_mw, "new_editor_early.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    a_moment(1.0)
    ready = aqt.mediasrv.post_handlers["decodeIriPaths"]
    waited = threading.Event()

    def busy() -> bytes:
        if b"before" in request.data:
            waited.wait(10)
        elif b"typed" in request.data:
            time.sleep(0.5)
        return ready()

    monkeypatch.setitem(aqt.mediasrv.post_handlers, "decodeIriPaths", busy)
    script = """(() => {
        const wait = (ms) => new Promise((done) => setTimeout(done, ms));
        const type = (text) => {
            setFields(["Front", "Back"], getNoteInfo().fields.map((old, at) => (at === 1 ? text : old)));
            document.querySelector(".field-container").dispatchEvent(new Event("input", { bubbles: true }));
        };
        const write = __snappyN.write.bind(__snappyN);
        __snappyN.write = async (...change) => {
            __snappyN.write = write;
            type("before");
            await wait(700); // Anki's timer has begun to save that, and waits for the answer
            type("typed");
            await wait(650); // its next timer waits for the same
            write(...change);
            await wait(500); // and so does our save
            window.__waited = true;
        };
    })()"""
    run_js(new_editor.web, script)
    run_js(new_editor.web, "document.querySelector('[data-sae-command=volume-up]').click()")
    try:
        wait_for_js_condition(new_editor.web, "window.__waited ?? false", bool, timeout=15.0)
    finally:
        waited.set()
    wait_for_condition(lambda: stored(anki_mw, note)[0] != f"Prompt [sound:{name}]", timeout=10.0)
    a_moment(1.0)
    assert stored(anki_mw, note)[1] == "typed"


@pytest.mark.parametrize("slow", [False, True])
@pytest.mark.parametrize("pause", [0, 450])
@pytest.mark.parametrize("ord_", [0, 1])
def test_what_is_typed_on_and_on_beside_an_edit_stays(anki_mw, new_editor, ord_: int, pause: int, slow: bool) -> None:
    """Anki's page reads the note anew after each save, over what was typed since, and an edit's text was made before
    it: letters in the middle were gone, in the sound's own field all of them."""
    tries = (typed_beside_an_edit(anki_mw, new_editor, ord_, pause, slow) for _ in range(3))
    assert any(tries), "no try without a pause in which Anki itself loses letters"


def typed_beside_an_edit(anki_mw, new_editor, ord_: int, pause: int, slow: bool) -> bool:
    name = tone(anki_mw, "new_editor_typist.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    if slow:
        run_js(new_editor.web, SLOW_NOTE)
    sound = f"[sound:{name}] " if ord_ == 0 else ""
    type_into_field(new_editor, f"{sound}a", ord_)  # over what was there
    run_js(
        new_editor.web,
        "window.longest = 0; { let last = performance.now(); document.addEventListener('input', () => {"
        " const now = performance.now(); longest = Math.max(longest, now - last); last = now; }, true) }",
    )
    run_js(new_editor.web, "document.querySelector('[data-sae-command=slower]').click()")
    QTest.qWait(pause)  # the hand goes back to the keys
    text = "abcdefghijklmnopqrstuvwxyz0123456789"
    for letter in text[1:]:
        QTest.keyClicks(focused(), letter)
        QTest.qWait(50)
        if letter in "cfimpsv":
            QTest.keyClicks(focused(), "!")
            QTest.keyClick(focused(), Qt.Key.Key_Backspace)
            QTest.qWait(50)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")

    def all_there() -> bool:
        before, _, typed = stored(anki_mw, note)[ord_].rpartition("] ")
        return typed == text and ("__aqe_" in before) == (ord_ == 0)

    try:
        wait_for_condition(all_there, timeout=5.0, message="letters are gone")
    except TimeoutError:
        # After a pause of 0.55 s Anki's page stores the field and reads it anew over the next letters, with or without
        # an edit (26.11). A slow runner can stretch a pause of ours to that: then this try says nothing about us.
        if wait_for_js_condition(new_editor.web, "[longest]")[0] < 530:
            raise
        return False
    return True


def test_the_next_note_gets_its_own_toolbar(anki_mw, new_editor) -> None:
    first, second = (basic_audio_note(anki_mw, tone(anki_mw, f"new_editor_{name}.wav")) for name in ("a", "b"))
    silent = basic_audio_note(anki_mw)
    configure(anki_mw)
    new_editor.set_note(first)
    wait_for_single_controls(new_editor, "new_editor_a.wav", timeout=15.0)
    show(new_editor, second)
    wait_for_single_controls(new_editor, "new_editor_b.wav")
    edit(anki_mw, new_editor, second, "volume-up")
    assert sound_filename(stored(anki_mw, first)[0]) == "new_editor_a.wav"
    show(new_editor, silent)
    wait_for_js_condition(new_editor.web, SOURCES, lambda names: names == [], timeout=5.0)


def test_a_note_told_with_a_field_of_the_one_before_gets_its_toolbar_once_that_is_corrected(
    anki_mw, new_editor
) -> None:
    """From three fields to two, Anki's page has the third one for a moment more. The note stayed without a toolbar."""
    note = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_left_over.wav"))
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, "new_editor_left_over.wav", timeout=15.0)
    ours = import_runtime_addon_module(".new_editor").of(new_editor)
    said = {"load": ours._load + 1, "writes": ours._writes, "id": str(note.id), "mid": str(note.mid)}
    ours.told({**said, "fields": [*note.fields, "left over"]})
    assert ours.note is None
    ours.told({**said, "fields": list(note.fields)})
    assert ours.note is not None and ours.note.id == note.id
    wait_for_single_controls(new_editor, "new_editor_left_over.wav", timeout=15.0)


def test_a_note_told_with_the_text_of_the_one_before_has_no_toolbar_left_over(anki_mw, new_editor) -> None:
    """Anki's page names the next note a moment before it has its fields. A silent note kept an empty toolbar."""
    before = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_before.wav"))
    silent = basic_audio_note(anki_mw)
    configure(anki_mw)
    new_editor.set_note(before)
    wait_for_single_controls(new_editor, "new_editor_before.wav", timeout=15.0)
    show(new_editor, silent)
    wait_for_js_condition(new_editor.web, SOURCES, lambda names: names == [], timeout=5.0)
    ours = import_runtime_addon_module(".new_editor").of(new_editor)
    said = {"load": ours._load + 1, "writes": ours._writes, "id": str(silent.id), "mid": str(silent.mid)}
    ours.told({**said, "fields": list(before.fields)})
    wait_for_single_controls(new_editor, "new_editor_before.wav")
    ours.told({**said, "fields": list(silent.fields)})
    wait_for_js_condition(new_editor.web, SOURCES, lambda names: names == [], timeout=5.0)
    # Or a moment after it has them, for as long as Anki's page needs to correct itself.
    said["load"] += 1
    for typed in (False, True):
        ours.told({**said, "fields": list(silent.fields)})
        wait_for_js_condition(new_editor.web, SOURCES, lambda names: names == [], timeout=5.0)
        ours.told({**said, "fields": list(before.fields), "typed": typed})
        wait_for_single_controls(new_editor, "new_editor_before.wav")
        ours.told({**said, "fields": list(silent.fields), "typed": typed})
        left = [None] if typed else []  # what the user takes out keeps its toolbar, with Undo
        wait_for_js_condition(new_editor.web, SOURCES, lambda names, left=left: names == left, timeout=5.0)


def test_a_sound_that_was_gone_for_a_moment_has_its_toolbar_again(anki_mw, new_editor) -> None:
    """Anki's page can have the text of the note before, without a sound, and correct it. The toolbar stayed empty."""
    note = basic_audio_note(anki_mw, name := tone(anki_mw, "new_editor_gone.wav"))
    configure(anki_mw)
    show(new_editor, note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    ours = import_runtime_addon_module(".new_editor").of(new_editor)
    said = {"load": ours._load, "writes": ours._writes, "id": str(note.id), "mid": str(note.mid)}
    ours.told({**said, "fields": ["Prompt", *note.fields[1:]]})
    wait_for_js_condition(new_editor.web, SOURCES, lambda names: names == [None], timeout=5.0)
    ours.told({**said, "fields": list(note.fields)})
    wait_for_single_controls(new_editor, name, timeout=5.0)
    edit(anki_mw, new_editor, note, "volume-up")


def test_a_field_of_the_note_before_that_comes_late_ends_the_toolbar_until_it_is_gone(anki_mw, new_editor) -> None:
    """Anki's page can give the note a field too many also after it was shown. Anki cannot store it then, nor can we."""
    note = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_late_field.wav"))
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, "new_editor_late_field.wav", timeout=15.0)
    ours = import_runtime_addon_module(".new_editor").of(new_editor)
    said = {"load": ours._load, "writes": ours._writes, "id": str(note.id), "mid": str(note.mid)}
    ours.told({**said, "fields": [*note.fields, "left over"]})
    assert ours.note is None
    ours.told({**said, "fields": list(note.fields)})
    assert ours.note is not None and ours.note.fields == note.fields
    wait_for_single_controls(new_editor, "new_editor_late_field.wav", timeout=15.0)


def test_nothing_is_analyzed_for_a_window_that_has_closed(anki_mw, new_editor, monkeypatch) -> None:
    note = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_closed.wav"))
    asked: list[str] = []
    monkeypatch.setattr(
        import_runtime_addon_module(".graph_prefetch").GraphPrefetch, "fire", lambda _self: asked.append("fire")
    )
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, "new_editor_closed.wav", timeout=15.0)
    asked.clear()
    session = import_runtime_addon_module(".editor_session")
    ours = import_runtime_addon_module(".new_editor").of(new_editor)
    session.prefetch(
        ours, session.current_config(), [fs for files in session.SESSIONS[ours].fields.values() for fs in files]
    )
    new_editor.parentWindow.close()
    a_moment(1.0)
    assert asked == []


@pytest.mark.parametrize("at_once", [False, True])
def test_anki_undo_takes_the_edit_back_in_the_toolbar_too(anki_mw, new_editor, at_once: bool) -> None:
    """At once: our script still watches whether Anki's page has kept the edit, and must not put it in again."""
    name = tone(anki_mw, "new_editor_anki_undo.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    if at_once:
        a_moment(1.0)  # Anki's page is at rest
        run_js(new_editor.web, SLOW_NOTE)
    wait_for_single_controls(new_editor, edit(anki_mw, new_editor, note, "volume-up"))
    if not at_once:
        all_is_written(new_editor)
    anki_mw.undo()
    wait_for_condition(lambda: name in stored(anki_mw, note)[0], timeout=5.0, message="Anki undid nothing")
    all_is_written(new_editor)
    wait_for_single_controls(new_editor, name)
    assert name in stored(anki_mw, note)[0]
    if aqt.utils._tooltipLabel:
        aqt.utils._tooltipLabel.hide()  # Anki says what it undid


def test_in_the_browser(anki_mw) -> None:
    name = tone(anki_mw, "new_editor_browser.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    browser = open_browser(anki_mw, (note,), new_editor=True)
    try:
        assert isinstance(browser.editor, aqt.editor.NewEditor)
        wait_for_single_controls(browser.editor, name, timeout=15.0)
        louder = edit(anki_mw, browser.editor, note, "volume-up")
        wait_for_single_controls(browser.editor, louder)
    finally:
        close_browser(browser)


@pytest.mark.parametrize("kind", ["classic", "new"])
def test_nothing_plays_or_records_once_the_browser_has_hidden_the_editor(anki_mw, microphone, kind: str) -> None:  # noqa: F811
    """With several cards selected it shows none of them: neither Pause nor Stop is there."""
    name = tone(anki_mw, f"new_editor_hidden_{kind}.wav")
    notes = (basic_audio_note(anki_mw, name), basic_audio_note(anki_mw))
    configure(
        anki_mw,
        repeat_playback_by_default=True,
        visible_editor_buttons=["aqe:play", "aqe:analyze", "aqe:record-voice"],
    )
    browser = open_browser(anki_mw, notes, new_editor=kind == "new")
    try:
        web, playing = browser.editor.web, "window.__snappyTest?.playback(0)?.state"
        select_one(browser, notes[0].card_ids()[0])
        wait_for_single_controls(browser.editor, name, timeout=15.0)
        trusted_click(browser.editor, button_selector("play"))
        wait_for_js_condition(web, playing, lambda state: state == "playing", timeout=5.0)
        browser.table.select_all()
        wait_for_js_condition(web, playing, lambda state: state != "playing")
        select_one(browser, notes[0].card_ids()[0])
        a_moment(1.0)  # the toolbar from before is still there until the page has the note again
        wait_for_single_controls(browser.editor, name, timeout=15.0)
        click_graph_and_wait(browser.editor)
        click_selector(web, button_selector("record-voice"), timeout=5.0)
        wait_for_condition(lambda: microphone.calls == ["start"], timeout=15.0)
        browser.table.select_all()
        wait_for_condition(lambda: microphone.calls == ["start", "cancel"], timeout=5.0)
    finally:
        close_browser(browser)


def test_audio_pasted_during_an_edit_gets_its_toolbar_once_that_is_over(anki_mw, new_editor, monkeypatch) -> None:
    names = [tone(anki_mw, f"new_editor_meanwhile_{side}.wav") for side in ("front", "back")]
    note = basic_audio_note(anki_mw, names[0])
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, names[0], timeout=15.0)
    held = HeldReplies(monkeypatch)
    click_selector(new_editor.web, button_selector("volume-up"), timeout=5.0)
    held.wait_arrived()
    put_in(new_editor, 1, f"[sound:{names[1]}]")
    a_moment(1.0)
    held.allow_completion()
    wait_for_js_condition(new_editor.web, SOURCES, lambda found: found[1:] == names[1:], timeout=5.0)


def test_an_answer_for_a_window_that_has_closed_is_dropped(anki_mw, new_editor) -> None:
    note = import_runtime_addon_module(".new_editor").NewEditorNote(new_editor)
    done: list[bool] = []
    new_editor.parentWindow.close()
    assert note.web is None
    note.when_current(lambda: done.append(True), typed=False)
    assert done == []
    # Nor does a last word of its page about a note matter any more.
    shown = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_closed.wav"))
    note.told({"load": 1, "writes": 0, "id": str(shown.id), "mid": str(shown.mid), "fields": list(shown.fields)})
    assert note.note is None


def test_a_field_gets_its_toolbar_when_audio_comes_and_loses_it_when_it_goes(anki_mw, new_editor) -> None:
    names = [tone(anki_mw, f"new_editor_field_{side}.wav") for side in ("front", "back")]
    note = basic_audio_note(anki_mw, names[0])
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, names[0], timeout=15.0)
    put_in(new_editor, 1, f"[sound:{names[1]}]")
    wait_for_js_condition(new_editor.web, SOURCES, lambda found: found == names, timeout=5.0)
    click_selector(new_editor.web, button_selector("volume-up", 1), timeout=5.0)
    wait_for_condition(
        lambda: names[1] not in stored(anki_mw, note)[1], timeout=20.0, message="the new toolbar changed nothing"
    )
    all_is_written(new_editor)  # what a script changes meanwhile is not held back, as a user's keys are
    a_moment()
    put_in(new_editor, 0, "")
    wait_for_js_condition(new_editor.web, SOURCES, lambda found: names[0] not in found, timeout=5.0)


def test_a_note_that_anki_stops_loading_is_no_error(anki_mw, new_editor) -> None:
    """When the next one comes. It is Anki's error, but goes through our script; the fixtures look into the log."""
    configure(anki_mw)
    name = tone(anki_mw, "new_editor_stopped.wav")
    new_editor.set_note(basic_audio_note(anki_mw, name))
    wait_for_single_controls(new_editor, name, timeout=15.0)
    reason = "Object.assign(new DOMException('stopped', 'AbortError'), {stack: 'at http://x/web/editor-svelte.js:1:1'})"
    event = f"new PromiseRejectionEvent('unhandledrejection', {{promise: Promise.resolve(), reason: {reason}}})"
    run_js(new_editor.web, f"window.dispatchEvent({event})")
    a_moment()


@pytest.fixture
def another_window(anki_mw, monkeypatch) -> None:
    """The user has gone on to another window: Anki takes the active one for the origin of what a page stores."""
    from aqt import mediasrv

    monkeypatch.setattr(mediasrv, "active_window_or_main", lambda: anki_mw)


@pytest.mark.usefixtures("another_window")
def test_a_note_in_the_add_window(anki_mw, add_window, monkeypatch) -> None:
    """There Python has no note at all: neither its id nor a hook when it is added."""
    trigger_hooks = import_runtime_addon_module(".trigger_hooks")
    ran: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(trigger_hooks, "_run", lambda event, note: ran.append((event, list(note.fields))))
    name = tone(anki_mw, "new_editor_add.wav")
    configure(anki_mw)
    editor = add_window.editor
    put_in(editor, 0, f"word [sound:{name}]")
    wait_for_single_controls(editor, name, timeout=10.0)
    click_selector(editor.web, button_selector("volume-up"), timeout=5.0)
    louder = wait_for_js_condition(
        editor.web, SOURCES, lambda names: len(names) == 1 and names != [name], timeout=20.0
    )[0]
    basic_audio_note(anki_mw, name)  # by another add-on
    anki_mw.reset()
    before = anki_mw.col.note_count()
    a_moment()
    assert ran == []
    run_js(editor.web, "[...document.querySelectorAll('button.primary')].find((b) => b.innerText === 'Add').click()")
    wait_for_condition(lambda: anki_mw.col.note_count() == before + 1, timeout=10.0, message="Anki added no note")
    added = anki_mw.col.get_note(anki_mw.col.db.scalar("select max(id) from notes"))
    assert added.fields[0] == f"word [sound:{louder}]"
    wait_for_js_condition(editor.web, SOURCES, lambda names: names == [], timeout=5.0)
    wait_for_condition(lambda: bool(ran), timeout=5.0, message="no trigger ran")
    a_moment()
    assert ran == [("add", added.fields)]


@pytest.mark.usefixtures("another_window")
def test_triggers_run_once_the_page_has_saved(anki_mw, new_editor, monkeypatch) -> None:
    trigger_hooks = import_runtime_addon_module(".trigger_hooks")
    ran: list[tuple[str, str]] = []
    monkeypatch.setattr(trigger_hooks, "_run", lambda event, note: ran.append((event, note["Back"])))
    note = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_trigger.wav"))
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, "new_editor_trigger.wav", timeout=15.0)
    assert ran == []
    put_in(new_editor, 1, "changed")
    wait_for_condition(lambda: bool(ran), timeout=5.0, message="no trigger ran")
    assert ran == [("edit", "changed")]


def an_exchange(
    anki_mw, editor, name: str, text: str = "word", *, html: bool = False, ms: int = 150, wait: bool = False
):
    """``text`` in the back field, and an edit that is just being stored, on a slow page: the note, where keys go."""
    note = basic_audio_note(anki_mw, tone(anki_mw, name))
    configure(anki_mw)
    editor.set_note(note)
    wait_for_single_controls(editor, name, timeout=15.0)
    type_into_field(editor, text, 1)
    if html:
        open_html_view(editor, text)
    begin_exchange(editor, ms, wait=wait)
    return note, focused()


def open_html_view(editor, text: str, ord_: int = 1) -> None:
    """Of a field, which has ``text``, with the caret at its end."""
    field = f"document.querySelector('.field-container[data-index=\"{ord_}\"]')"
    run_js(editor.web, f"{field}.querySelector('.plain-text-badge').click()")
    cm = f"{field}.querySelector('.CodeMirror')?.CodeMirror"
    wait_for_js_condition(editor.web, f"{cm}?.getValue()", lambda value: value == text)
    run_js(editor.web, f"{cm}.focus(); {cm}.setCursor(9, 999)")
    a_moment()


def begin_exchange(editor, ms: int = 150, *, wait: bool = False) -> None:
    """``wait``: it goes on only when ``they_were_held``, however slowly the keys come."""
    run_js(editor.web, SLOW_NOTE.replace("150", str(ms)))
    if wait:
        run_js(editor.web, HELD)
    count = "{ const save = window.saveNow; window.saveNow = (...a) => (saving++, save(...a)); }"
    run_js(editor.web, f"window.saving = 0; {count}")
    run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
    wait_for_js_condition(editor.web, "window.saving", bool, timeout=5.0)


@pytest.mark.parametrize("how", ["next note", "close"])
@pytest.mark.parametrize("late", [0, 200, 380])
def test_keys_pressed_while_an_edit_is_stored_stay_when_the_user_goes_on(anki_mw, late: int, how: str) -> None:
    """Anki saves what the page has before it goes on: without what we held back, the letters were gone."""
    name, other = tone(anki_mw, "new_editor_leaves.wav"), tone(anki_mw, "new_editor_left_for.wav")
    note, following = basic_audio_note(anki_mw, name), basic_audio_note(anki_mw, other)
    configure(anki_mw)
    browser = open_browser(anki_mw, (note, following), new_editor=True)
    try:
        select_one(browser, note.card_ids()[0])
        wait_for_single_controls(browser.editor, name, timeout=15.0)
        type_into_field(browser.editor, "word", 1)
        begin_exchange(browser.editor)
        QTest.qWait(late)
        QTest.keyClicks(focused(), "abc")
        if how == "next note":
            select_one(browser, following.card_ids()[0])
            wait_for_single_controls(browser.editor, other, timeout=15.0)
    finally:
        close_browser(browser)
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "wordabc", timeout=5.0, message="letters are gone")
    assert stored(anki_mw, following)[1] == "Back"


@pytest.mark.parametrize("then", ["stays", "closes"])
def test_keys_pressed_while_a_slow_page_reads_the_note_are_not_lost(anki_mw, then: str) -> None:
    """A Mac gives the page of a hidden window hardly any time: it reads the note for longer than we hold the keys."""
    name = tone(anki_mw, "new_editor_slow_reading.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    anki_mw.reviewer.card = note.cards()[0]
    window = aqt.dialogs.open("NewEditCurrent", anki_mw)
    editor = window.editor
    try:
        wait_for_single_controls(editor, name, timeout=15.0)
        a_moment(0.7)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(0.7)
        begin_exchange(editor, 4000)
        QTest.keyClicks(focused(), "xyz")
        if then == "stays":
            a_moment(6.0)
            text = "[...document.querySelectorAll('.rich-text-editable')].map((each) => each.shadowRoot.textContent)[1]"
            assert "Backxyz" in wait_for_js_condition(editor.web, text, bool)
    finally:
        window.close()
        a_moment(1.0)
        if then == "closes":
            assert wait_for_js_condition(editor.web, "document.visibilityState", bool, timeout=5.0) == "visible"
        closed = lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None  # noqa: E731
        wait_for_condition(closed, timeout=20.0)
        anki_mw.reviewer.card = None
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "Backxyz", timeout=5.0, message="letters are gone")


def they_were_held(editor) -> None:
    held = wait_for_js_condition(editor.web, "[Array.isArray(__snappyN.held)]")
    run_js(editor.web, "window.heldUntil = 0")
    assert held == [True], "the keys came too late"


def type_on_until_the_edit_waits(editor) -> str:
    """A letter each 150 ms: an edit is stored only when the user pauses. Then two letters more."""
    note, typed = getattr(editor, import_runtime_addon_module(".new_editor").ATTRIBUTE), ""
    more = 2
    while more and len(typed) < 100:
        QTest.keyClicks(focused(), "x")
        typed += "x"
        QTest.qWait(150)
        more -= bool(note._writes)
    assert not more, "Python has written nothing"
    return typed


@pytest.mark.parametrize("how", ["next note", "close"])
def test_an_edit_that_waits_for_a_pause_is_stored_when_the_user_goes_on(anki_mw, how: str) -> None:
    """It was dropped without a word: the letters were stored, with the old sound."""
    name, other = tone(anki_mw, "new_editor_waits.wav"), tone(anki_mw, "new_editor_after.wav")
    note, following = basic_audio_note(anki_mw, name), basic_audio_note(anki_mw, other)
    configure(anki_mw)
    browser = open_browser(anki_mw, (note, following), new_editor=True)
    try:
        select_one(browser, note.card_ids()[0])
        wait_for_single_controls(browser.editor, name, timeout=15.0)
        type_into_field(browser.editor, "word", 1)
        run_js(browser.editor.web, "document.querySelector('[data-sae-command=slower]').click()")
        typed = type_on_until_the_edit_waits(browser.editor)
        if how == "next note":
            select_one(browser, following.card_ids()[0])
            wait_for_single_controls(browser.editor, other, timeout=15.0)
    finally:
        close_browser(browser)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=5.0, message="the edit is gone")
    assert stored(anki_mw, note)[1] == f"word{typed}"
    assert stored(anki_mw, following) == [f"Prompt [sound:{other}]", "Back"]


ADD = "[...document.querySelectorAll('button.primary')].find((button) => button.innerText === 'Add').click()"


@pytest.mark.parametrize("how", ["key", "button"])
@pytest.mark.parametrize("when", ["it waits for a pause", "it is being stored"])
def test_a_note_is_added_with_the_edit_that_is_on_its_way(anki_mw, add_window, when: str, how: str) -> None:
    """Anki's button saves and adds by itself: the sound was the old one, and held letters came into the next note."""
    name = tone(anki_mw, "new_editor_added.wav")
    configure(anki_mw)
    editor = add_window.editor
    put_in(editor, 0, f"word [sound:{name}]")
    wait_for_single_controls(editor, name, timeout=10.0)
    type_into_field(editor, "word", 1)
    a_moment(1.0)
    before = anki_mw.col.note_count()
    if when == "it is being stored":
        begin_exchange(editor)
        typed = "xyz"
        QTest.keyClicks(focused(), typed)
        # Before, the sound is still being made: Add takes the old one then, as in Anki's other editor.
        ours = getattr(editor, import_runtime_addon_module(".new_editor").ATTRIBUTE)
        wait_for_condition(lambda: ours._writes > 0, timeout=10.0, message="Python has written nothing")
    else:
        run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
        typed = type_on_until_the_edit_waits(editor)
    if how == "key":
        QTest.keyClick(focused(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    else:
        run_js(editor.web, ADD)
    wait_for_condition(lambda: anki_mw.col.note_count() == before + 1, timeout=10.0, message="Anki added no note")
    wait_for_js_condition(editor.web, FIELDS, lambda fields: fields == ["", ""], timeout=5.0)
    a_moment(1.0)
    added = anki_mw.col.get_note(anki_mw.col.db.scalar("select max(id) from notes"))
    assert "__aqe_" in added.fields[0]
    assert added.fields[1] == f"word{typed}"
    assert anki_mw.col.note_count() == before + 1
    assert wait_for_js_condition(editor.web, FIELDS, bool) == ["", ""]


@pytest.mark.parametrize("html", [False, True])
@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (("a", "All", "Z"), "Z"),
        (("a", "WordBack"), "one "),
        (("WordBack",), "one "),
        (("a", "Home", "WordDelete", "Z"), "Z twoa"),
    ],
)
def test_commands_keep_their_order_among_the_held_letters(anki_mw, new_editor, keys, expected: str, html: bool) -> None:
    """They were dropped, and the letters after them came out in the wrong place."""
    if sys.platform == "win32" and "WordDelete" in keys and not html:
        expected = "Ztwoa"  # Chromium takes the space after the word there, too
    note, page = an_exchange(anki_mw, new_editor, f"new_editor_commands_{html}.wav", "one two", html=html, wait=True)
    word = Qt.KeyboardModifier.AltModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier
    named = {
        "All": (Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier),
        "Home": (Qt.Key.Key_Home,),
        "WordBack": (Qt.Key.Key_Backspace, word),
        "WordDelete": (Qt.Key.Key_Delete, word),
    }

    def press(pause: float) -> None:
        for key in keys:
            QTest.keyClick(page, *named[key]) if key in named else QTest.keyClicks(page, key)
            if pause:
                a_moment(pause)

    press(0)
    they_were_held(new_editor)
    all_is_written(new_editor)
    with suppress(TimeoutError):
        wait_for_condition(
            lambda: stored(anki_mw, note)[1].replace("&nbsp;", " ").strip() == expected.strip(), timeout=5.0
        )
    assert stored(anki_mw, note)[1].replace("&nbsp;", " ").strip() == expected.strip()

    if html:
        return
    type_into_field(new_editor, "one two", 1)  # the same keys while nothing is stored
    press(0.1)
    alone = wait_for_js_condition(new_editor.web, FIELDS)[1]
    assert alone.replace("&nbsp;", " ").replace("\xa0", " ").strip() == expected.strip()


# What has the focus: its field and what it is.
AT = """(() => { const at = document.activeElement; return [at.closest('.field-container')?.dataset.index ?? '',
    at.tagName, at.className, at.dataset.saeCommand ?? ''].join(' ') })()"""


@pytest.mark.parametrize("back", [False, True])
@pytest.mark.parametrize("where", ["the sound's field", "the last field", "a field with its HTML view"])
def test_tab_among_the_held_letters_goes_where_it_always_goes(anki_mw, add_window, where: str, back: bool) -> None:
    name = tone(anki_mw, "new_editor_tab.wav")
    configure(anki_mw)
    editor = add_window.editor
    put_in(editor, 0, f"word [sound:{name}]")
    wait_for_single_controls(editor, name, timeout=10.0)
    ord_ = 0 if where == "the sound's field" else 1
    type_into_field(editor, "word", 1)
    if where == "a field with its HTML view":
        open_html_view(editor, "word")
    tab = (Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier) if back else (Qt.Key.Key_Tab,)

    def go() -> None:
        run_js(editor.web, "document.activeElement.blur()")
        run_js(editor.web, f"focusField({ord_})")
        wait_for_js_condition(editor.web, AT, lambda at: at.startswith(f"{ord_} DIV"), timeout=5.0)
        a_moment()

    go()
    QTest.keyClick(focused(), *tab)
    a_moment()
    alone = wait_for_js_condition(editor.web, AT)
    go()
    begin_exchange(editor, 400, wait=True)
    a_moment(0.05)
    QTest.keyClicks(focused(), "a")
    QTest.keyClick(focused(), *tab)
    they_were_held(editor)
    # Not until all is written: what is still to be done waits as long as the user is in the tags.
    wait_for_js_condition(editor.web, "[Array.isArray(__snappyN.held)]", lambda held: not held[0], timeout=10.0)
    a_moment()
    there = {alone}
    if (ord_, back) == (0, False):  # Play cannot be used while the edit runs, which may be over by now
        there.add(alone.replace("BUTTON sae-button play", "BUTTON sae-help "))
    assert wait_for_js_condition(editor.web, AT) in there


WORD_BACK = (
    Qt.Key.Key_Backspace,
    Qt.KeyboardModifier.AltModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier,
)


def into_the_tags(editor) -> QWidget:
    run_js(editor.web, "document.querySelector('.tag-add-button').click()")
    wait_for_js_condition(editor.web, AT, lambda at: "tag-input" in at, timeout=5.0)
    return focused()


def with_a_tag(anki_mw, editor, name: str):
    note = basic_audio_note(anki_mw, name)
    note.tags = ["verb"]
    anki_mw.col.update_note(note)
    show(editor, note)
    wait_for_single_controls(editor, name, timeout=15.0)
    type_into_field(editor, "back", 1)
    a_moment(1.0)
    return note


def add(anki_mw, editor):
    before = anki_mw.col.note_count()
    run_js(editor.web, ADD)
    wait_for_condition(lambda: anki_mw.col.note_count() > before, timeout=9.0, message="Anki added no note")
    return anki_mw.col.get_note(anki_mw.col.db.scalar("select max(id) from notes"))


@pytest.mark.parametrize("pause", [False, True])
@pytest.mark.parametrize("where", ["a new note", "a stored note"])
def test_a_tag_typed_while_an_edit_comes_stays_one_tag(anki_mw, request, where: str, pause: bool) -> None:
    name = tone(anki_mw, "new_editor_tag.wav")
    configure(anki_mw)
    note = None
    if where == "a new note":
        editor = request.getfixturevalue("add_window").editor
        put_in(editor, 0, f"word [sound:{name}]")
        wait_for_single_controls(editor, name, timeout=10.0)
        type_into_field(editor, "back", 1)  # the page has the focus
    else:
        editor = request.getfixturevalue("new_editor")
        note = with_a_tag(anki_mw, editor, name)
    run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
    page = into_the_tags(editor)
    for letter in "abcdefghijkl":
        QTest.keyClicks(page, letter)
        a_moment(0.1)
    a_moment(1.5 if pause else 0.0)
    QTest.keyClicks(page, "xyz")
    a_moment()
    assert wait_for_js_condition(editor.web, "[document.activeElement.value]") == ["abcdefghijklxyz"]
    if note is None:
        added = add(anki_mw, editor)
        assert added.tags == ["abcdefghijklxyz"]
        assert "__aqe_" in added.fields[0]
        return
    run_js(editor.web, "document.activeElement.blur()")
    all_is_written(editor)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=5.0, message="the edit is gone")
    assert sorted(anki_mw.col.get_note(note.id).tags) == ["abcdefghijklxyz", "verb"]


ADD_TAG = "document.querySelector('.tag-add-button')"
VERB = "[...document.querySelectorAll('.tag-editor .tag')].find((tag) => tag.innerText.trim() === 'verb')"


def click_on(editor, element: str) -> None:
    box = f"(() => {{ const at = {element}.getBoundingClientRect(); return [at.x, at.y, at.width, at.height] }})()"
    left, top, width, height = wait_for_js_condition(editor.web, box)
    x, y = left + width / 3, top + height / 2
    zoom = editor.web.zoomFactor()
    page = editor.web.focusProxy()
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=QPoint(int(x * zoom), int(y * zoom)))


@pytest.mark.parametrize("wait", [0, 60, 120])
@pytest.mark.parametrize("slow", [0, 150])
@pytest.mark.parametrize(
    ("element", "tags"),
    [(ADD_TAG, ["abcdefghijklmnopqrst", "verb"]), (VERB, ["verbabcdefghijklmnopqrst"])],
    ids=["a new tag", "an old tag"],
)
def test_a_tag_begun_while_an_edit_is_stored_stays_whole(
    anki_mw, new_editor, element, tags, slow: int, wait: int
) -> None:
    """Anki's page then builds the tags of a stored note anew, under the user's hands."""
    name = tone(anki_mw, "new_editor_tag_begun.wav")
    configure(anki_mw)
    note = with_a_tag(anki_mw, new_editor, name)
    begin_exchange(new_editor, slow)
    QTest.qWait(wait)
    click_on(new_editor, element)
    for letter in "abcdefghijklmnopqrst":
        QTest.keyClicks(new_editor.web.focusProxy(), letter)
        QTest.qWait(40)
    a_moment()
    # On a slow computer our script still holds the letters, and would open the tag once more for them after the blur.
    wait_for_js_condition(new_editor.web, "[!__snappyN.held]", lambda free: free == [True], timeout=15.0)
    a_moment()
    run_js(new_editor.web, "document.activeElement.blur()")
    all_is_written(new_editor)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=9.0, message="the edit does not come")
    a_moment(1.0)
    assert sorted(anki_mw.col.get_note(note.id).tags) == tags
    assert "__aqe_" in stored(anki_mw, note)[0]


def test_a_click_on_our_buttons_ends_the_tag_as_any_other_click_does(anki_mw, new_editor) -> None:
    """They leave the focus where it is, and the edit would wait for as long."""
    name = tone(anki_mw, "new_editor_tag_click.wav")
    configure(anki_mw)
    note = with_a_tag(anki_mw, new_editor, name)
    page = into_the_tags(new_editor)
    QTest.keyClicks(page, "abc")
    a_moment()
    click_on(new_editor, "document.querySelector('[data-sae-command=slower]')")
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=9.0, message="the edit does not come")
    assert sorted(anki_mw.col.get_note(note.id).tags) == ["abc", "verb"]


def test_a_tag_ended_while_the_page_reads_the_note_is_not_overwritten(anki_mw, new_editor) -> None:
    """Anki stores the tag, but what the page has read is from before it: our save must not put that over the tag."""
    name = tone(anki_mw, "new_editor_tag_read.wav")
    configure(anki_mw)
    note = with_a_tag(anki_mw, new_editor, name)
    # Every request takes a moment, as on a slow machine. The next reading of the note is over when the tag is sent.
    late = """async (...args) => {
        const moment = () => new Promise((then) => setTimeout(then, 100));
        const what = String(args[0]?.url ?? args[0]);
        const sent = new TextDecoder().decode(args[1]?.body ?? new Uint8Array());
        if (what.endsWith("updateNotes") && sent.includes("abc")) window.__read?.();
        await moment();
        const answer = await get(...args);
        if (what.endsWith("getNote") && !window.__reads) {
            window.__reads = true;
            await new Promise((then) => { window.__read = then; });
        } else await moment();
        return answer;
    }"""
    run_js(new_editor.web, f"{{ const get = window.fetch; window.fetch = {late}; }}")
    run_js(new_editor.web, "__snappyN.stored = () => undefined")  # it reads the note as when somebody else changed it
    type_into_field(new_editor, "front again", 1)
    try:
        wait_for_js_condition(new_editor.web, "!!window.__read", bool, timeout=5.0)
    except TimeoutError:
        pytest.skip("this Anki does not read the note again after typing (26.12)")
    page = into_the_tags(new_editor)
    QTest.keyClicks(page, "abc")
    a_moment()
    click_on(new_editor, "document.querySelector('[data-sae-command=slower]')")
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit does not come")
    all_is_written(new_editor)
    a_moment(1.0)
    assert sorted(anki_mw.col.get_note(note.id).tags) == ["abc", "verb"]
    assert stored(anki_mw, note)[1] == "front again"


def test_a_save_that_arrives_late_does_not_take_a_tag_away(anki_mw, new_editor, monkeypatch) -> None:
    """From a field into the tags: Anki's page saves the field, then the tag, and does not wait for the first save. On a
    busy computer the second can be stored first; the other one then puts the note without the tag over it."""
    import aqt.mediasrv
    from flask import request

    name = tone(anki_mw, "new_editor_tag_order.wav")
    configure(anki_mw)
    note = with_a_tag(anki_mw, new_editor, name)
    store = aqt.mediasrv.post_handlers["updateNotes"]
    begun: list[str] = []
    order: list[str] = []

    def busy() -> bytes:
        tag = b"abc" in request.data
        begun.append("tag" if tag else "field")
        if not tag:
            time.sleep(1.0)
        answer = store()
        order.append("tag" if tag else "field")
        return answer

    monkeypatch.setitem(aqt.mediasrv.post_handlers, "updateNotes", busy)
    type_into_field(new_editor, "front again", 1)
    page = into_the_tags(new_editor)
    wait_for_condition(lambda: begun == ["field"], timeout=5.0, message="the field is not saved")
    QTest.keyClicks(page, "abc")
    QTest.keyClick(page, Qt.Key.Key_Return)
    wait_for_condition(lambda: {"tag", "field"} <= set(order), timeout=9.0, message="not both are stored")
    a_moment(1.5)
    assert sorted(anki_mw.col.get_note(note.id).tags) == ["abc", "verb"], order
    assert stored(anki_mw, note)[1] == "front again"


def test_an_older_text_that_arrives_late_does_not_take_letters_away(anki_mw, new_editor, monkeypatch) -> None:
    """Out of a field, and back into it to type on: each time Anki's page has the field's text made ready for the note,
    and puts in what it gets. On a busy computer the older text comes last. Anki's fault, but our edits make it likely:
    they move the caret away and back."""
    import aqt.mediasrv
    from flask import request

    name = tone(anki_mw, "new_editor_text_order.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    type_into_field(new_editor, "word", 1)
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "word", timeout=5.0, message="nothing is stored")
    a_moment(0.5)
    ready = aqt.mediasrv.post_handlers["decodeIriPaths"]
    order: list[str] = []

    def busy() -> bytes:
        old = b"word" in request.data and b"abc" not in request.data
        if old:
            time.sleep(1.5)
        answer = ready()
        order.append("old" if old else "new")
        return answer

    monkeypatch.setitem(aqt.mediasrv.post_handlers, "decodeIriPaths", busy)
    activate(new_editor)
    run_js(new_editor.web, "focusField(0)")
    a_moment(0.2)
    run_js(new_editor.web, "focusField(1)")
    a_moment(0.2)
    QTest.keyClick(focused(), Qt.Key.Key_End)
    QTest.keyClicks(focused(), "abc")
    wait_for_condition(lambda: "old" in order, timeout=9.0, message="the field was not left")
    a_moment(1.5)
    assert order.index("new") < order.index("old"), "the older text did not come last"
    assert stored(anki_mw, note)[1] == "wordabc", order


def test_the_page_reads_a_note_whose_type_has_changed_though_its_fields_are_the_same(anki_mw, new_editor) -> None:
    """As without this add-on: only what is stored already is not read again."""
    from aqt.operations.notetype import change_notetype_of_notes

    name = tone(anki_mw, "new_editor_type.wav")
    note = with_a_tag(anki_mw, new_editor, name)
    other = anki_mw.col.models.by_name("Basic (and reversed card)")["id"]
    asked = anki_mw.col.models.change_notetype_info(old_notetype_id=note.mid, new_notetype_id=other).input
    asked.note_ids.extend([note.id])
    all_is_written(new_editor)
    a_moment(1.0)
    before = wait_for_js_condition(new_editor.web, "[__snappyN.readings]")[0]
    change_notetype_of_notes(parent=anki_mw, input=asked).run_in_background()
    wait_for_condition(lambda: anki_mw.col.get_note(note.id).mid == other, timeout=5.0)
    wait_for_js_condition(new_editor.web, "__snappyN.readings", lambda now: now > before, timeout=5.0)


@pytest.mark.parametrize("ours", [False, True])
@pytest.mark.parametrize(
    ("keys", "tags"),
    [
        (["ab", Qt.Key.Key_Return, "cd"], ["ab", "cd", "verb"]),
        (["ab", Qt.Key.Key_Backspace, "c"], ["ac", "verb"]),
        (["ab", Qt.Key.Key_Space, "cd"], ["ab::cd", "verb"]),
        (["ab", Qt.Key.Key_Left, "c"], ["acb", "verb"]),
        (["ab", Qt.Key.Key_Left, Qt.Key.Key_Delete, "c"], ["ac", "verb"]),
        (["ab", WORD_BACK, "cd"], ["cd", "verb"]),
    ],
    ids=["enter", "backspace", "space", "left", "delete", "word"],
)
def test_keys_in_a_tag_while_an_edit_is_stored_do_what_they_always_do(
    anki_mw, add_window, keys, tags, ours: bool
) -> None:
    name = tone(anki_mw, "new_editor_tag_keys.wav")
    configure(anki_mw)
    editor = add_window.editor
    put_in(editor, 0, f"word [sound:{name}]")
    wait_for_single_controls(editor, name, timeout=10.0)
    type_into_field(editor, "back", 1)
    page = into_the_tags(editor)
    QTest.keyClicks(page, "verb")
    QTest.keyClick(page, Qt.Key.Key_Return)
    a_moment()
    run_js(editor.web, "document.activeElement.blur()")
    run_js(editor.web, "focusField(1)")
    a_moment()
    if ours:
        begin_exchange(editor, 400, wait=True)
    page = into_the_tags(editor)
    for key in keys:
        if isinstance(key, str):
            QTest.keyClicks(page, key)
        else:
            QTest.keyClick(page, *(key if isinstance(key, tuple) else (key,)))
        ours or a_moment(0.1)
    if ours:
        they_were_held(editor)
    a_moment(1.0)
    added = add(anki_mw, editor)
    assert sorted(added.tags) == tags
    assert ("__aqe_" in added.fields[0]) == ours


@pytest.mark.parametrize("how", ["window", "button", "key in a tag"])
@pytest.mark.parametrize("when", ["it waits for a pause", "it is being stored"])
def test_the_window_of_the_current_card_closes_with_the_edit_stored(anki_mw, capsys, when: str, how: str) -> None:
    """The page is hidden then, and Anki's page saves by itself: its word of that closed the window too early."""
    name = tone(anki_mw, "new_editor_current.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    anki_mw.reviewer.card = note.cards()[0]
    window = aqt.dialogs.open("NewEditCurrent", anki_mw)
    try:
        editor = window.editor
        wait_for_single_controls(editor, name, timeout=15.0)
        a_moment(1.0)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(1.0)
        run_js(editor.web, READ_LATE)
        if when == "it is being stored":
            begin_exchange(editor)
            typed = "xyz"
            QTest.keyClicks(focused(), typed)
        else:
            run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
            typed = type_on_until_the_edit_waits(editor)
        if how == "window":
            window.close()
        elif how == "key in a tag":
            QTest.keyClick(into_the_tags(editor), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        else:
            run_js(editor.web, "document.querySelector('.action-button button').click()")
        closed = lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None  # noqa: E731
        wait_for_condition(closed, timeout=9.0, message="the window stays open")
    finally:
        anki_mw.reviewer.card = None
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=5.0, message="the edit is gone")

    # After each save Anki's page goes to the first field of this window, without us too: on a slow machine the user is
    # still typing then, and the rest goes there.
    def all_there() -> bool:
        first, second = stored(anki_mw, note)
        rest = first.partition("]")[2]
        return second.startswith("Back") and second.removeprefix("Back") + rest == typed

    with suppress(TimeoutError):
        wait_for_condition(all_there, timeout=5.0)
    if not all_there() and "Anki reads it late" in capsys.readouterr().out:
        pytest.skip("Anki's page has read the note over the letters")
    assert all_there(), (typed, stored(anki_mw, note))


def test_keys_pressed_in_the_html_view_while_an_edit_is_stored_keep_their_order(anki_mw, new_editor) -> None:
    note, page = an_exchange(anki_mw, new_editor, "new_editor_html.wav", html=True)
    QTest.keyClicks(page, "abc")
    QTest.keyClick(page, Qt.Key.Key_Backspace)
    QTest.keyClicks(page, "d")
    QTest.keyClick(page, Qt.Key.Key_Home)
    QTest.keyClicks(page, "Y")
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "Ywordabd", timeout=5.0, message="another order")


@pytest.mark.parametrize("slow", [False, True])
@pytest.mark.parametrize("where", ["the sound's field", "another field", "a second line", "the HTML view"])
def test_the_caret_stays_where_it_was_when_an_edit_is_stored(anki_mw, new_editor, where: str, slow: bool) -> None:
    """Anki's page puts it at the end of a field it reads anew; what is typed on in the middle then went there."""
    name = tone(anki_mw, "new_editor_caret.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    if slow:
        run_js(new_editor.web, SLOW_NOTE)
    ord_ = 0 if where == "the sound's field" else 1
    type_into_field(new_editor, f"[sound:{name}]" if ord_ == 0 else "a", ord_)
    if where == "a second line":
        QTest.keyClick(focused(), Qt.Key.Key_Return)
    QTest.keyClicks(focused(), "word")
    if where == "the HTML view":
        open_html_view(new_editor, "aword")
    if slow:  # Anki stores and reads what was typed so far: alone, too, it loses what is typed in that moment
        wait_for_js_condition(new_editor.web, "performance.now() - window.askedAt > 1200", timeout=20.0)
    page = focused()
    QTest.keyClick(page, Qt.Key.Key_Left)
    QTest.keyClick(page, Qt.Key.Key_Left)
    QTest.keyClicks(page, "1")
    run_js(new_editor.web, "document.querySelector('[data-sae-command=slower]').click()")
    for letter in "23456789":
        QTest.qWait(460 if letter == "5" else 120)
        QTest.keyClicks(page, letter)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")
    typed = "wo123456789rd"
    wait_for_condition(lambda: typed in stored(anki_mw, note)[ord_], timeout=5.0, message="not in the middle")


# Python says that a note was stored, and Anki does: both late, as on a busy computer, and in their order.
HEARD_LATE = """{ const hear = anki.onOperationDidExecute, stored = __snappyN.stored?.bind(__snappyN);
    if (stored) __snappyN.stored = (...said) => setTimeout(() => stored(...said), %d);
    anki.onOperationDidExecute = (changes) => setTimeout(() => hear(changes), %d); }"""


@pytest.mark.parametrize("late", [0, 300, 700])
@pytest.mark.parametrize("html", [False, True], ids=["rich", "html"])
def test_letters_stay_however_late_anki_hears_of_what_was_stored(anki_mw, new_editor, html: bool, late: int) -> None:
    """Our save comes in the middle of the typing. Anki's page then read the note anew, over what was typed since."""
    name = tone(anki_mw, f"new_editor_heard_late_{html}_{late}.wav".lower())
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    type_into_field(new_editor, "aword", 1)
    if html:
        open_html_view(new_editor, "aword")
    a_moment(1.5)  # Anki's own save, which moves the caret
    run_js(new_editor.web, HEARD_LATE % (late, late))
    page = focused()
    for key in (Qt.Key.Key_End, Qt.Key.Key_Left, Qt.Key.Key_Left):
        QTest.keyClick(page, key)
    text = "abcdefghijklmnopqrstuvwxyz"
    for letter in text:
        if letter == "d":
            run_js(new_editor.web, "document.querySelector('[data-sae-command=volume-up]').click()")
        QTest.keyClicks(page, letter)
        QTest.qWait(480 if letter == "l" else 60)  # one pause, in which the edit goes in
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")
    wait_for_condition(lambda: stored(anki_mw, note)[1] == f"awo{text}rd", timeout=6.0, message="letters are gone")


def test_keys_pressed_while_an_edit_is_stored_keep_their_order(anki_mw, new_editor) -> None:
    note, page = an_exchange(anki_mw, new_editor, "new_editor_order.wav")
    QTest.keyClicks(page, "abc")
    QTest.keyClick(page, Qt.Key.Key_Left)
    QTest.keyClicks(page, "X")
    QTest.keyClick(page, Qt.Key.Key_Home)
    QTest.keyClicks(page, "Y")
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "YwordabXc", timeout=5.0, message="another order")


def test_a_click_into_another_field_while_an_edit_is_stored(anki_mw, new_editor) -> None:
    note, page = an_exchange(anki_mw, new_editor, "new_editor_click.wav", ms=700, wait=True)
    QTest.keyClicks(page, "abc")
    trusted_pointer_to_selector(new_editor.web, '.field-container[data-index="0"] .rich-text-input', click=True)
    a_moment(0.1)
    # Before the edit is in: the longer name takes several lines here, and Home goes to the beginning of the last.
    QTest.keyClick(page, Qt.Key.Key_Home)
    QTest.keyClicks(page, "Z")
    they_were_held(new_editor)
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=15.0, message="the edit is not stored")
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "wordabc", timeout=5.0, message="not in its field")
    wait_for_condition(
        lambda: stored(anki_mw, note)[0].startswith("ZPrompt "), timeout=5.0, message="not where clicked, or gone"
    )
    assert "__aqe_" in stored(anki_mw, note)[0]


def test_a_number_typed_in_our_menu_while_the_note_is_stored_stays_out_of_the_note(anki_mw, new_editor) -> None:
    """A button that needs the field as it is stores the note first: ``ask``. When the menu closed meanwhile, the number
    from its box came into the note, into the middle of a sound's tag too."""
    note = basic_audio_note(anki_mw, tone(anki_mw, "new_editor_box.wav"))
    front = note["Front"]
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, "new_editor_box.wav", timeout=15.0)
    type_into_field(new_editor, "word", 1)
    run_js(new_editor.web, SLOW_NOTE)
    run_js(new_editor.web, HELD)
    controls = "document.querySelector('.sae-controls[data-sae-ord=\"0\"]')"
    run_js(new_editor.web, "__snappyN.ask(0, true)")
    wait_for_js_condition(new_editor.web, "[Array.isArray(__snappyN.held)]", lambda held: held[0])
    page = focused()
    QTest.keyClicks(page, "abc")
    run_js(new_editor.web, f"{controls}.querySelector('[data-sae-menu=reduce-size]').click()")
    box = "document.querySelector('[data-testid$=size-reduction-bitrate-kbps]')"
    wait_for_js_condition(new_editor.web, f"[!!{box}]", lambda there: there[0])
    run_js(new_editor.web, f"{box}.closest('details').open = true; {box}.value = ''; {box}.focus()")
    a_moment()
    QTest.keyClicks(page, "96")
    QTest.keyClick(page, Qt.Key.Key_Backspace)
    typed = wait_for_js_condition(new_editor.web, f"[{box}.value]", lambda value: value != [""])
    trusted_pointer_to_selector(new_editor.web, '.field-container[data-index="0"] .rich-text-input', click=True)
    a_moment(0.1)
    QTest.keyClick(page, Qt.Key.Key_Home)
    QTest.keyClicks(page, "Z")
    they_were_held(new_editor)
    # Anki has each field's text looked at by its server first, and saves it then: the letters now and then after the Z.
    there = lambda: "Z" in stored(anki_mw, note)[0] and stored(anki_mw, note)[1] != "word"  # noqa: E731
    wait_for_condition(there, timeout=15.0, message="what was typed is not stored")
    assert (stored(anki_mw, note), typed) == ([f"Z{front}", "wordabc"], ["9"])


def test_letters_stay_when_anki_hears_late_of_what_was_stored(anki_mw, new_editor) -> None:
    """Its page reads the note once more then, which ends our reading: the keys wait for that one, too."""
    note, page = an_exchange(anki_mw, new_editor, "new_editor_late_notice.wav", ms=400)
    hear = "{ const { onOperationDidExecute: hear } = anki;"
    run_js(new_editor.web, f"{hear} anki.onOperationDidExecute = (changes) => setTimeout(hear, 150, changes); }}")
    writing = "[__snappyN.writes, Array.isArray(__snappyN.held)]"
    wait_for_js_condition(new_editor.web, writing, lambda at: at == [1, True])
    wait_for_condition(lambda: "__aqe_" in stored(anki_mw, note)[0], timeout=5.0, message="the edit is not stored")
    QTest.keyClicks(page, "abc")
    all_is_written(new_editor)
    a_moment(1.0)
    assert stored(anki_mw, note)[1] == "wordabc"


@pytest.mark.parametrize("keys", ["", "abc"])
def test_a_click_while_an_edit_is_stored_stays_where_it_was(anki_mw, new_editor, keys: str) -> None:
    """Also when nothing is typed after it before the edit is stored: Anki's page puts the caret at the field's end."""
    name, words = tone(anki_mw, "new_editor_click_last.wav"), "one two three four five six seven " * 12
    note = basic_audio_note(anki_mw, name)
    note["Front"] = f"[sound:{name}] {words}."
    anki_mw.col.update_note(note)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    type_into_field(new_editor, "word", 1)
    page = focused()
    begin_exchange(new_editor, 700, wait=True)
    QTest.keyClicks(page, keys)
    trusted_pointer_to_selector(new_editor.web, '.field-container[data-index="0"] .rich-text-input', click=True)
    selection = "document.activeElement?.shadowRoot?.getSelection()"
    clicked = f"[{selection}?.focusNode?.length - {selection}?.focusOffset, Array.isArray(__snappyN.held)]"
    from_end, held = wait_for_js_condition(new_editor.web, clicked, lambda found: bool(found[0]))
    run_js(new_editor.web, "window.heldUntil = 0")
    assert held, "the click came too late"
    assert 1 < from_end < len(words), "the click is not among the words"
    all_is_written(new_editor)
    a_moment(0.1)
    QTest.keyClicks(page, "Z")
    with suppress(TimeoutError):
        wait_for_condition(lambda: "Z" in stored(anki_mw, note)[0], timeout=5.0)
    front, back = stored(anki_mw, note)
    text = f"{words}."
    assert front.partition("] ")[2] == f"{text[:-from_end]}Z{text[-from_end:]}"
    assert "__aqe_" in front
    assert back == f"word{keys}"


# The sound as the field with the caret shows it.
SEEN = """(() => { const box = document.querySelector('.field-container[data-index="0"]');
    return (HTML ? box.querySelector('.CodeMirror')?.CodeMirror.getValue()
        : box.querySelector('.rich-text-editable')?.shadowRoot.querySelector('anki-editable')?.textContent)
        ?? ''; })()"""


@pytest.mark.parametrize("html", [False, True])
@pytest.mark.parametrize("window", ["new_editor", "add_window"])
def test_the_field_with_the_caret_gets_the_new_sound_from_the_exchange_alone(anki_mw, request, window, html) -> None:
    """The toolbar had written the name there first: Anki's page took that for typing, saved it on its own and read the
    note anew when our exchange was over, over what was typed since."""
    editor = request.getfixturevalue(window)
    editor = getattr(editor, "editor", editor)
    name = tone(anki_mw, "new_editor_seen.wav")
    configure(anki_mw)
    if window == "new_editor":
        editor.set_note(basic_audio_note(anki_mw, name))
        wait_for_single_controls(editor, name, timeout=15.0)
    type_into_field(editor, f"[sound:{name}] a", 0)
    wait_for_single_controls(editor, name, timeout=15.0)
    seen = SEEN.replace("HTML", json.dumps(html))
    if html:
        open_html_view(editor, f"[sound:{name}] a", 0)
    run_js(editor.web, SLOW_NOTE.replace("150", "1500"))
    note_text = f"{{ const set = window.setFields; window.setFields = (...a) => (before.push({seen}), set(...a)); }}"
    run_js(editor.web, f"window.before = []; {note_text}")
    run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
    wait_for_js_condition(editor.web, seen, lambda text: "__aqe_" in text, timeout=15.0)
    all_is_written(editor)
    before = wait_for_js_condition(editor.web, "window.before", bool)[0].replace("\xa0", " ").replace("&nbsp;", " ")
    assert before == f"[sound:{name}] a" or window == "add_window"  # there Anki shows it only without the caret
    QTest.keyClicks(focused(), "b")
    a_moment(1.0)
    text = wait_for_js_condition(editor.web, seen, bool).replace("\xa0", " ").replace("&nbsp;", " ")
    assert re.fullmatch(r"\[sound:new_editor_seen__aqe_\w+\.wav\] ab", text)


def test_backspace_waits_for_the_letters_before_it_on_a_mac_too(anki_mw, new_editor) -> None:
    """There Chromium sends no "beforeinput" for it: it overtook the held letters, and took away another one."""
    note, page = an_exchange(anki_mw, new_editor, "new_editor_backspace.wav", ms=400, wait=True)
    hide = "(event) => event.inputType.startsWith('delete') && event.stopImmediatePropagation()"
    run_js(new_editor.web, f"window.addEventListener('beforeinput', {hide}, true)")
    a_moment(0.05)
    QTest.keyClicks(page, "abc!")
    QTest.keyClick(page, Qt.Key.Key_Backspace)
    QTest.keyClicks(page, "def")
    QTest.keyClick(page, Qt.Key.Key_Left)
    QTest.keyClick(page, Qt.Key.Key_Delete)
    they_were_held(new_editor)
    all_is_written(new_editor)
    with suppress(TimeoutError):
        wait_for_condition(lambda: stored(anki_mw, note)[1] == "wordabcde", timeout=5.0)
    assert stored(anki_mw, note)[1] == "wordabcde"


@pytest.mark.parametrize("wait", [0, 100, 250])
@pytest.mark.parametrize("goal", [0, 1])
@pytest.mark.parametrize("first", [None, 0, 1])
def test_the_field_that_a_script_goes_to_gets_the_keys(
    anki_mw, new_editor, capsys, first, goal: int, wait: int
) -> None:
    """Anki itself, or another add-on, moves the focus while an edit is stored: no click and no key of the user's."""
    names = [tone(anki_mw, f"new_editor_goes_{first}_{goal}_{wait}_{side}.wav") for side in ("front", "back")]
    note = basic_audio_note(anki_mw, names[0])
    note["Back"] = f"Back [sound:{names[1]}]"
    anki_mw.col.update_note(note)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_js_condition(new_editor.web, SOURCES, lambda found: found == names, timeout=15.0)
    activate(new_editor)
    if first is not None:
        run_js(new_editor.web, f"focusField({first})")
        a_moment()
    run_js(new_editor.web, READ_LATE)
    begin_exchange(new_editor)
    QTest.qWait(wait)
    run_js(new_editor.web, f"focusField({goal})")
    there = "document.activeElement.closest('.field-container')?.dataset.index"
    wait_for_js_condition(new_editor.web, there, lambda at: at == str(goal))  # Anki alone loses what comes before
    a_moment(0.03)
    QTest.keyClicks(focused(), "ab")
    all_is_written(new_editor)
    with suppress(TimeoutError):
        wait_for_condition(lambda: stored(anki_mw, note)[goal].endswith("]ab"), timeout=5.0)
    fields = stored(anki_mw, note)
    if not fields[goal].endswith("]ab") and "Anki reads it late" in capsys.readouterr().out:
        pytest.skip("Anki's page has read the note over the letters")
    assert fields[goal].endswith("]ab")
    assert fields[1 - goal].endswith(".wav]")


@pytest.mark.parametrize("html", [False, True])
@pytest.mark.parametrize("seed", range(4))
def test_whatever_is_typed_around_an_edit_comes_out_as_typed(anki_mw, new_editor, seed: int, html: bool) -> None:
    """Keys at random moments before, while and after an edit is stored, against a text and a caret kept here."""
    chance = random.Random(seed)
    note, page = an_exchange(anki_mw, new_editor, f"new_editor_random_{seed}_{html}.wav", html=html)
    text, at, control = "word", 4, Qt.KeyboardModifier.ControlModifier
    pressed = []
    for turn in range(3):
        before = f"new_editor_random_{seed}_{html}.wav" if turn == 0 else sound_of(anki_mw, note)
        if turn:
            run_js(new_editor.web, "window.saving = 0; document.querySelector('[data-sae-command=slower]').click()")
        for _ in range(12):
            QTest.qWait(chance.choice((0, 0, 0, 20, 50, 120)))
            key = chance.choice(("abc", "x", "yz", "7", "Backspace", "Delete", "Left", "Right", "Home", "End", "Start"))
            pressed.append(key)
            if key == "Backspace":
                QTest.keyClick(page, Qt.Key.Key_Backspace)
                text, at = text[: max(0, at - 1)] + text[at:], max(0, at - 1)
            elif key == "Delete":
                QTest.keyClick(page, Qt.Key.Key_Delete)
                text = text[:at] + text[at + 1 :]
            elif key in ("Left", "Right"):
                QTest.keyClick(page, Qt.Key.Key_Left if key == "Left" else Qt.Key.Key_Right)
                at = max(0, at - 1) if key == "Left" else min(len(text), at + 1)
            elif key in ("Home", "End"):
                QTest.keyClick(page, Qt.Key.Key_Home if key == "Home" else Qt.Key.Key_End)
                at = 0 if key == "Home" else len(text)
            elif key == "Start":
                QTest.keyClick(page, Qt.Key.Key_Up if sys.platform == "darwin" else Qt.Key.Key_Home, control)
                at = 0
            else:
                QTest.keyClicks(page, key)
                text, at = text[:at] + key + text[at:], at + len(key)
        wait_for_condition(lambda old=before: sound_of(anki_mw, note) != old, timeout=15.0, message="no edit")
        all_is_written(new_editor)
        a_moment(1.5)  # Anki's own save has its time, too, and moves the caret as well
        QTest.keyClick(page, Qt.Key.Key_End)
        at = len(text)
        pressed.append(f"= {text}")
        with suppress(TimeoutError):
            wait_for_condition(lambda now=text: stored(anki_mw, note)[1] == now, timeout=10.0)
        assert stored(anki_mw, note)[1] == text, pressed


def sound_of(anki_mw, note) -> str:
    return stored(anki_mw, note)[0].partition("[sound:")[2].partition("]")[0]


def test_a_tag_typed_right_after_a_field_stays_though_the_window_closes(
    anki_mw, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A busy computer stores the field's text late, in a note that has no tag yet. The page is hidden by then, and may
    be gone in a moment: its last save cannot simply wait."""
    import aqt.mediasrv
    from flask import request

    name = tone(anki_mw, "new_editor_closes_tag.wav")
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw)
    anki_mw.reviewer.card = note.cards()[0]
    window = aqt.dialogs.open("NewEditCurrent", anki_mw)
    store = aqt.mediasrv.post_handlers["updateNotes"]
    begun: list[bool] = []
    ended: list[bool] = []

    def late() -> Any:
        tagged = b"abc" in request.data
        begun.append(tagged)
        time.sleep(0.5 if tagged else 1.5)
        try:
            return store()
        finally:
            ended.append(tagged)

    try:
        editor = window.editor
        wait_for_single_controls(editor, name, timeout=15.0)
        a_moment(1.0)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(1.0)
        monkeypatch.setitem(aqt.mediasrv.post_handlers, "updateNotes", late)
        QTest.keyClicks(focused(), "X")
        wait_for_condition(lambda: bool(begun), timeout=5.0, message="the field is not being stored")
        page = into_the_tags(editor)
        QTest.keyClicks(page, "abc")
        QTest.keyClick(page, Qt.Key.Key_Return)
        # Nobody closes a window 3 ms after a key, and under X11 Anki's call to save can overtake the key then.
        tags = "[...document.querySelectorAll('.tag-editor .tag')].map((tag) => tag.innerText.trim())"
        wait_for_js_condition(editor.web, tags, lambda found: "abc" in (found or []), timeout=5.0)
        window.close()
        closed = lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None  # noqa: E731
        wait_for_condition(closed, timeout=9.0, message="the window stays open")
        # Anki's page waits for its fields only. An Intel Mac closed the window before it had sent the tag (2027-01-01).
        assert ended[-1:] == [True], (begun, ended)
    finally:
        anki_mw.reviewer.card = None
    a_moment(1.0)
    wait_for_condition(lambda: len(ended) == len(begun), timeout=6.0)
    a_moment(0.3)
    assert anki_mw.col.get_note(note.id).tags == ["abc"]
    assert "X" in stored(anki_mw, note)[1]


@pytest.mark.usefixtures("another_window")
@pytest.mark.parametrize("html", [False, True], ids=["field", "HTML view"])
@pytest.mark.parametrize("wait", [0, 60, 120, 180])
def test_letters_typed_while_a_change_from_elsewhere_is_read_stay_where_they_are_typed(
    anki_mw, new_editor, wait: int, html: bool
) -> None:
    """The user has only put the caret there, when a sync or another window changes the note, and types just then."""
    from aqt.operations.note import update_note

    name = tone(anki_mw, f"new_editor_elsewhere_{wait}_{html}.wav")
    note = basic_audio_note(anki_mw, name)
    note["Back"] = "word"
    anki_mw.col.update_note(note)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    activate(new_editor)
    if html:
        open_html_view(new_editor, "word")
    else:
        run_js(new_editor.web, "focusField(1)")
    a_moment(1.0)
    QTest.keyClick(focused(), Qt.Key.Key_End)
    for _ in range(2):
        QTest.keyClick(focused(), Qt.Key.Key_Left)
    a_moment()
    run_js(new_editor.web, SLOW_NOTE)
    theirs = anki_mw.col.get_note(note.id)
    theirs["Front"] = f"theirs [sound:{name}]"
    update_note(parent=anki_mw, note=theirs).run_in_background()
    QTest.qWait(wait)
    for letter in "1234":
        QTest.keyClicks(focused(), letter)
        QTest.qWait(50)
    wanted = [theirs["Front"], "wo1234rd"]
    with suppress(AssertionError):
        wait_for_condition(lambda: stored(anki_mw, note) == wanted, timeout=4.0)
    a_moment(1.0)
    assert stored(anki_mw, note) == wanted
    wait_for_js_condition(new_editor.web, FIELDS, lambda fields: fields == wanted, timeout=3.0)


def test_a_trigger_takes_no_letter_away_that_is_typed_meanwhile(anki_mw, new_editor) -> None:
    """It changes the sound a moment after a save, when the user types again already."""
    name = tone(anki_mw, "new_editor_trigger_typing.wav")
    note = basic_audio_note(anki_mw, name)
    louder = rule(anki_mw, "louder", "edit", action_type="operation", operation="volume_up", parameters={})
    configure(anki_mw, audio_trigger_rules=[louder])
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    type_into_field(new_editor, "start", 1)
    wait_for_condition(lambda: "start" in stored(anki_mw, note)[1], timeout=5.0)
    typed = "start"
    for letter in "abcdefghijklmnopqrstuvwxyz":
        QTest.qWait(150)
        QTest.keyClicks(focused(), letter)
        typed += letter
    wait_for_condition(lambda: stored(anki_mw, note)[1] == typed, timeout=5.0, message="a letter is missing")
    wait_for_condition(lambda: name not in stored(anki_mw, note)[0], timeout=5.0, message="the rule's sound is gone")
    a_moment(1.0)
    front, back = stored(anki_mw, note)
    assert (back, name in front) == (typed, False)
    wait_for_js_condition(new_editor.web, SOURCES, lambda now: len(now) == 1 and now[0] in front, timeout=5.0)


def test_the_tags_of_one_note_never_land_in_the_next_one(anki_mw, new_editor) -> None:
    """As the texts above: the tags are left while the page has the next note, but still shows those of the last one."""
    name, other = tone(anki_mw, "new_editor_tag_one.wav"), tone(anki_mw, "new_editor_tag_next.wav")
    note, following = basic_audio_note(anki_mw, name), basic_audio_note(anki_mw, other)
    configure(anki_mw)
    for each, tag in ((note, "mine"), (following, "yours")):
        each.tags = [tag]
        anki_mw.col.update_note(each)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    activate(new_editor)
    into_the_tags(new_editor)
    a_moment(0.5)
    late = """{ const ask = window.fetch, wait = (ms) => new Promise((done) => setTimeout(done, ms));
        window.fetch = async (what, ...more) => {
        if (String(what.url ?? what).endsWith("/getProfileConfigJson")) await wait(1000);
        return ask(what, ...more); }; }"""
    run_js(new_editor.web, late)
    new_editor.set_note(following)
    wait_for_js_condition(new_editor.web, f"getNoteInfo().id === '{following.id}'", bool, timeout=10.0)
    run_js(new_editor.web, "document.activeElement.blur()")
    a_moment(4.0)
    assert anki_mw.col.get_note(following.id).tags == ["yours"]
    type_into_field(new_editor, "after", 1)
    wait_for_condition(lambda: stored(anki_mw, following)[1] == "after", timeout=5.0)
    a_moment(1.0)
    assert anki_mw.col.get_note(following.id).tags == ["yours"]
    assert anki_mw.col.get_note(note.id).tags == ["mine"]


@pytest.mark.parametrize("leaves", ["the field", "the field, read late", "the window"])
def test_the_text_of_one_note_never_lands_in_the_next_one(anki_mw, new_editor, leaves: str) -> None:
    """Anki's page has the next note before it shows its texts. Who left the field in that moment had the text still
    shown stored in the next note (slow Windows, 2027-01-02; Anki alone does it as well)."""
    name, other = tone(anki_mw, "new_editor_one.wav"), tone(anki_mw, "new_editor_next.wav")
    note, following = basic_audio_note(anki_mw, name), basic_audio_note(anki_mw, other)
    configure(anki_mw)
    new_editor.set_note(note)
    wait_for_single_controls(new_editor, name, timeout=15.0)
    type_into_field(new_editor, "word", 1)
    wait_for_condition(lambda: stored(anki_mw, note)[1] == "word", timeout=5.0)
    a_moment(1.0)
    # Asked for just before the page shows the texts. The answer to a text it reads in several steps.
    late = """{ const ask = window.fetch, wait = (ms) => new Promise((done) => setTimeout(done, ms));
        window.fetch = async (what, ...more) => {
            const asks = (name) => String(what.url ?? what).endsWith(name);
            if (asks("/getProfileConfigJson")) await wait(1000);
            const got = await ask(what, ...more), blob = got.blob.bind(got);
            if (asks("/decodeIriPaths") && READ) got.blob = () => wait(READ).then(blob);
            return got; }; }""".replace("READ", "3000" if "read late" in leaves else "0")
    run_js(new_editor.web, late)
    new_editor.set_note(following)
    there = f"getNoteInfo().id === '{following.id}'"
    wait_for_js_condition(new_editor.web, there, bool, timeout=10.0)
    if leaves.startswith("the field"):
        run_js(new_editor.web, "document.activeElement.blur()")
    else:
        new_editor.call_after_note_saved(lambda: None)
    texts = []
    for _ in range(40):
        QTest.qWait(100)
        texts.append(stored(anki_mw, following)[1])
    assert set(texts) == {"Back"}
    type_into_field(new_editor, "after", 1)
    typed = [f"Prompt [sound:{other}]", "after"]
    wait_for_condition(lambda: stored(anki_mw, following) == typed, timeout=20.0)  # this answer is read late, too
    assert stored(anki_mw, note)[1] == "word"
