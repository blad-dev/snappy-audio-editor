"""Somebody types on and on in Anki's new editor, with edits of the sound in between, and no letter may be lost.

Anki's page loses letters by itself (26.11, without us too): 0.6 s after the last key it stores the note, reads it anew,
and puts that into the fields. What was typed meanwhile is gone, and the caret is at the field's end. ``WATCH`` counts
the letters typed in such a moment while our script holds nothing back: what is missing then says nothing about us.
Anything else that is missing is our fault."""

from __future__ import annotations

import json
import os
import random
import time
from typing import Any

import aqt.editor
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from tests.e2e.editor_helpers import basic_audio_note, type_into_field, wait_for_single_controls
from tests.e2e.helpers import run_js, wait_for_js_condition
from tests.e2e.playback_helpers import configure
from tests.e2e.test_new_editor_workflow import (
    all_is_written,
    focused,
    new_editor,  # noqa: F401
    open_html_view,
    stored,
    tone,
)

pytestmark = pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="this Anki has only the classic editor")

SECONDS = float(os.environ.get("SNAPPY_TYPING_SECONDS", "20"))
SEEDS = os.environ.get("SNAPPY_TYPING_SEEDS", "1")
PAUSES = (0, 0, 20, 60, 120, 120, 200, 460)  # ms before a key
LONG_PAUSE = 0.02  # how often one is so long that Anki stores and reads the note
LETTERS = "abcdefghijklmnopqrstuvwxyz0123456789"

WATCH = """(() => {
    const start = performance.now(), log = window.typingLog = [];
    const ours = () => Array.isArray(__snappyN.held);
    const tell = (what) => log.push([Math.round(performance.now() - start), ours() ? `${what} (we hold)` : what]);
    let reading = false, typed = -Infinity, busy = -Infinity; // when Anki's page last stored, read or heard something
    window.quiet = () => !reading && performance.now() - Math.max(busy, typed) > 800;
    window.atRisk = 0;
    window.newBurst = () => { atRisk = log.length = 0; return true; };
    const risky = () => { atRisk += 1; tell('at risk: Anki reads'); };
    const heard = anki.onOperationDidExecute, { fetch } = window;
    anki.onOperationDidExecute = (changes) => {
        const { readings } = __snappyN;
        if (changes.noteText) { tell('told'); busy = performance.now(); }
        heard(changes);
        // Our script lets Anki read only what is new. A letter is in the page's note, and stored, only 600 ms after the
        // last one.
        if (__snappyN.readings === readings || ours()) return;
        reading = true;
        if (performance.now() - typed < 600) risky(); };
    window.fetch = async (...asked) => {
        const url = String(asked[0].url ?? asked[0]).split('/').pop();
        if (url === 'getMetaJson') reading = false; // the note is in the fields
        if (!/^(getNote|updateNotes|getMetaJson)$/.test(url)) return fetch(...asked);
        tell(url);
        try { return await fetch(...asked); } finally { busy = performance.now(); tell(`${url} ends`); } };
    for (const type of ['beforeinput', 'input', 'focusin', 'focusout'])
        addEventListener(type, (event) => {
            tell(`${type} ${event.data ?? ''}`);
            if (type !== 'input') return;
            typed = performance.now();
            if (reading && !ours()) risky();
        }, true);
    for (const name of ['ask', 'write']) {
        const work = __snappyN[name].bind(__snappyN);
        __snappyN[name] = (...said) => { tell(`${name} ${said[0]}`); return work(...said); }; }
})()"""


def seeds() -> list[int]:
    first, _, last = SEEDS.partition("-")
    return list(range(int(first), int(last or first) + 1))


@pytest.mark.parametrize("html", [False, True], ids=["rich", "html"])
@pytest.mark.parametrize("seed", seeds())
def test_no_letter_is_lost_around_edits(anki_mw, new_editor, seed: int, html: bool) -> None:  # noqa: F811
    chance, ends = random.Random(f"{seed} {html}"), time.monotonic() + SECONDS
    configure(anki_mw)
    bursts = notes = ankis = 0
    while time.monotonic() < ends:
        name = tone(anki_mw, f"typing_{seed}_{html}_{notes}.wav".lower())
        note = basic_audio_note(anki_mw, name)
        new_editor.set_note(note)
        wait_for_single_controls(new_editor, name, timeout=15.0)
        if not notes:
            run_js(new_editor.web, WATCH)
        notes += 1
        type_into_field(new_editor, "aword", 1)
        if html:
            open_html_view(new_editor, "aword")
        before = "awo"
        for command in ("volume-up", "volume-down", "volume-up"):
            typed = a_burst(anki_mw, new_editor, note, chance, before, "rd", command)
            bursts += 1
            if typed is None:
                ankis += 1
                break  # nobody knows what is there now: on with another note
            before = typed
    print(f"seed {seed}: {bursts} bursts of typing, Anki itself lost letters in {ankis}")
    assert bursts > ankis, "Anki itself lost letters each time: this says nothing about us"


def a_burst(
    anki_mw, editor: Any, note: Any, chance: random.Random, before: str, after: str, command: str
) -> str | None:
    """Ten letters in the middle of the field, and an edit at some moment. What is before the caret then, or None when
    Anki's page has lost some."""
    page, at, typed = focused(), chance.randrange(10), ""
    wait_for_js_condition(editor.web, "quiet()", bool, timeout=20.0)  # its last reading would move the caret
    for key in (Qt.Key.Key_End, *[Qt.Key.Key_Left] * len(after)):
        QTest.keyClick(page, key)
    wait_for_js_condition(editor.web, "newBurst()", bool)  # it is so before the first letter
    for step in range(10):
        QTest.qWait(700 if chance.random() < LONG_PAUSE else chance.choice(PAUSES))
        if step == at:
            run_js(editor.web, f"document.querySelector('[data-sae-command={command}]').click()")
        letter = chance.choice(LETTERS)
        typed += letter
        QTest.keyClicks(page, letter)
        before += letter
        if chance.random() < 0.1:
            typed += "<"
            QTest.keyClick(page, Qt.Key.Key_Backspace)
            before = before[:-1]
    expected, deadline = before + after, time.monotonic() + 8
    while time.monotonic() < deadline:
        all_is_written(editor)
        QTest.qWait(300)
        if stored(anki_mw, note)[1] == expected and "__aqe_" in stored(anki_mw, note)[0]:
            return before
    at_risk, log, shown = wait_for_js_condition(editor.web, "[atRisk, typingLog, getNoteInfo().fields[1]]")
    if at_risk:
        return None
    said = f"typed {typed}: {stored(anki_mw, note)[1]!r} is not {expected!r}"
    raise AssertionError(f"{said}; page {shown!r}, {json.dumps(log)}")
