"""Not for the add-on: what does a page do once its window is hidden (branch check/hidden-page only)?"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import aqt
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.editor_helpers import activate, basic_audio_note, focused, wait_for_single_controls
from tests.e2e.helpers import run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure
from tests.e2e.test_new_editor_workflow import a_moment, begin_exchange, stored, tone

OUT = Path("e2e-artifacts/hidden.txt")
LOG = """window.L = []; { const put = (...a) => L.push([Math.round(performance.now()), ...a]); let last = performance.now();
setInterval(() => { const now = performance.now(); if (now - last > 400) put('timer late', Math.round(now - last)); last = now; }, 100);
for (const n of ['visibilitychange','freeze','resume']) document.addEventListener(n, () => put(n, document.visibilityState), true);
const { fetch } = window; window.fetch = async (...asked) => { const u = String(asked[0].url ?? asked[0]).split('/').pop(); put('ask', u);
  try { const a = await fetch(...asked); put('answer', u, a.status); return a; } catch (e) { put('failed', u, String(e)); throw e; } }; }"""


def tell(text: str) -> None:
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("a") as out:
        out.write(text + "\n")


def processes() -> str:
    told = subprocess.run(["ps", "-axo", "pid,pri,nice,stat,%cpu,time,command"], capture_output=True, text=True, check=False).stdout
    return "\n".join("    " + line[:110] for line in told.splitlines() if "WebEngineProcess" in line or "pytest" in line)


@pytest.mark.parametrize("main", ["alone", "main window"])
@pytest.mark.parametrize("who", ["ours", "anki"])
def test_hidden(anki_mw, who: str, main: str) -> None:
    configure(anki_mw)
    if main == "main window":
        anki_mw.show()
    stood = 0
    for turn in range(10):
        name = tone(anki_mw, f"hidden_{who}_{main[:4]}_{turn}.wav")
        note = basic_audio_note(anki_mw, name)
        anki_mw.reviewer.card = note.cards()[0]
        window = aqt.dialogs.open("NewEditCurrent", anki_mw)
        editor = window.editor
        wait_for_single_controls(editor, name, timeout=15.0)
        a_moment(0.7)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(0.7)
        run_js(editor.web, LOG)
        if who == "ours":
            begin_exchange(editor)
        QTest.keyClicks(focused(), "xyz")
        began, answers = time.monotonic(), []
        run_js(editor.web, "L.push([Math.round(performance.now()), 'close'])")
        window.close()
        closed = lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None  # noqa: E731
        asked = 0.0
        try:
            while not closed() and time.monotonic() - began < 6:
                if time.monotonic() - began > asked:
                    asked += 1.0
                    at = time.monotonic() - began
                    run_js(editor.web, "performance.now()", lambda now, at=at: answers.append((round(at, 1), round(time.monotonic() - began, 1), now)))
                a_moment(0.05)
        except RuntimeError:
            pass
        lasted = time.monotonic() - began
        tell(f"{who}, {main}, {turn}: {'closed' if closed() else 'STANDS STILL'} after {lasted:.1f} s; {stored(anki_mw, note)[1]}; answers {answers}")
        if not closed():
            stood += 1
            tell(processes())
            tell(f"    visible: {editor.web.isVisible()}, lifecycle {editor.web.page().lifecycleState()}, page visible {editor.web.page().isVisible()}")
            window.show()
            a_moment(1.0)
            if not closed():
                tell(f"    shown again: {wait_for_js_condition(editor.web, 'L', bool, timeout=9.0)}")
                window.close()
                wait_for_condition(closed, timeout=9.0)
            tell(f"    at the end: {stored(anki_mw, note)}")
        anki_mw.reviewer.card = None
    tell(f"== {who}, {main}: {stood} of 10")
