"""Not for the add-on: where does each letter go that is typed in "Edit Current" while an edit waits (branch check/hidden-page)?"""

from __future__ import annotations

import json
import os
from pathlib import Path

import aqt
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.editor_helpers import activate, basic_audio_note, focused, wait_for_single_controls
from tests.e2e.helpers import run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.test_new_editor_workflow import a_moment, stored, tone

OUT = Path(os.environ.get("LOST_OUT", "e2e-artifacts/lost.txt"))

LOG = """{ const where = () => { const e = document.activeElement; const f = e?.closest?.('.field-container');
  return e === document.body ? 'NOWHERE' : f ? 'field ' + f.dataset.index : e?.className || e?.tagName; };
localStorage.lost = ''; const put = (...a) => { localStorage.lost += JSON.stringify([Math.round(performance.now()), ...a, where(), Array.isArray(__snappyN.held) ? 'held' : 'free']) + '\\n'; };
for (const n of ['keydown', 'beforeinput', 'input']) window.addEventListener(n, (e) => put(n, e.key ?? e.data), true);
for (const n of ['focusin', 'focusout']) window.addEventListener(n, () => put(n), true);
const { fetch } = window; window.fetch = (...asked) => { const u = String(asked[0].url ?? asked[0]).split('/').pop();
  if (/getNote$|updateNotes|getMetaJson/.test(u)) put(u); return fetch(...asked); };
const heard = anki.onOperationDidExecute; anki.onOperationDidExecute = (c) => { if (c.noteText) put('told'); heard(c); }; }"""


@pytest.mark.parametrize("end", ["wait", "script", "mouse", "window"])
def test_lost(anki_mw, end: str) -> None:
    configure(anki_mw)
    writes = import_runtime_addon_module(".new_editor").ATTRIBUTE
    bad, before = 0, None
    OUT.parent.mkdir(exist_ok=True)
    for turn in range(int(os.environ.get("LOST_TURNS", "9"))):
        name = tone(anki_mw, f"lost_{turn}.wav")
        note = basic_audio_note(anki_mw, name)
        anki_mw.reviewer.card = note.cards()[0]
        window = aqt.dialogs.open("NewEditCurrent", anki_mw)
        editor = window.editor
        wait_for_single_controls(editor, name, timeout=40.0)
        a_moment(1.5)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(1.0)
        late = [wait_for_js_condition(editor.web, "[localStorage.lost ?? '']", bool, timeout=20.0)[0]]
        if before is not None:
            before["log"] = late[0]
            with OUT.open("a") as out:
                out.write(json.dumps(before) + "\n")
        run_js(editor.web, LOG)
        run_js(editor.web, "document.querySelector('[data-sae-command=slower]').click()")
        typed, more, state = "", 6, getattr(editor, writes)
        while more and len(typed) < 52:
            letter = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"[len(typed)]
            QTest.keyClicks(focused(), letter)
            typed += letter
            QTest.qWait(150)
            more -= bool(state._writes)
        run_js(editor.web, "localStorage.lost += 'CLOSE\\\\n'") if end == "wait" else None
        if end == "script":
            run_js(editor.web, "document.querySelector('.action-button button').click()")
        elif end == "mouse":
            trusted_click(editor, ".action-button button")
        else:
            if end == "wait":
                a_moment(4.0)
            window.close()
        wait_for_condition(lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None, timeout=40.0)
        a_moment(1.0)
        front, back = stored(anki_mw, note)
        got = back.removeprefix("Back") + front.partition("]")[2]
        lost = [letter for letter in typed if letter not in got]
        bad += bool(lost)
        before = {"end": end, "turn": turn, "typed": typed, "front": front.partition("]")[2], "back": back, "lost": lost}
        anki_mw.reviewer.card = None
        QTest.qWait(300)
    with OUT.open("a") as out:
        out.write(json.dumps({"end": end, "bad": bad}) + "\n")
