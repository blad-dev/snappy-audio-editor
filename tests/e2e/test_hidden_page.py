"""Not for the add-on: what does a page do once its window is hidden (branch check/hidden-page only)?"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import aqt
import pytest
from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtTest import QTest

from tests.e2e.conftest import import_runtime_addon_module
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


# As much as is left to be done after one of our edits, with nothing of ours: Anki's own page asks Anki's own server.
WORK = """{ let working = true; const tell = window.bridgeCommand; // it says "saved" too when it loses the focus
window.bridgeCommand = (what, ...more) => (working && what === 'saved' ? undefined : tell(what, ...more));
const save = window.saveNow; window.saveNow = async (...a) => { for (let i = 0; i < 10; i += 1) {
    await (await fetch('/_anki/decodeIriPaths', { method: 'POST', headers: { 'Content-Type': 'application/binary' } })).arrayBuffer();
    if (i % 3 === 2) await new Promise((done) => setTimeout(done, 150)); }
  working = false; return save(...a); }; }"""
TURNS = 10


class KeptVisible(QObject):
    """The repair to try: the page stays visible for the browser while its window is hidden already."""

    def eventFilter(self, web, event):  # noqa: N802
        if event.type() == QEvent.Type.Hide:
            QTimer.singleShot(0, lambda: web.page().setVisible(True))
        return False


@pytest.mark.parametrize("who", ["ours", "kept visible", "anki with work", "anki"])
def test_hidden(anki_mw, monkeypatch, who: str) -> None:
    ours = who in ("ours", "kept visible")
    if not ours:
        monkeypatch.setattr(import_runtime_addon_module(".new_editor"), "on_editor_did_init", lambda editor: None)
    configure(anki_mw)
    stood, keeper = [], KeptVisible()
    for turn in range(TURNS):
        name = tone(anki_mw, f"hidden_{who.replace(' ', '_')}_{turn}.wav")
        note = basic_audio_note(anki_mw, name)
        anki_mw.reviewer.card = note.cards()[0]
        window = aqt.dialogs.open("NewEditCurrent", anki_mw)
        editor = window.editor
        loaded = "(() => { try { return getNoteInfo().id } catch { return null } })()"
        wait_for_js_condition(editor.web, loaded, lambda now: now == str(note.id), timeout=15.0)
        if ours:
            wait_for_single_controls(editor, name, timeout=15.0)
        else:
            assert wait_for_js_condition(editor.web, "[typeof __snappyN]") == ["undefined"]
        a_moment(0.7)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(0.7)
        if ours:
            begin_exchange(editor)
        elif who == "anki with work":
            run_js(editor.web, WORK)
        if who == "kept visible":
            editor.web.installEventFilter(keeper)
        QTest.keyClicks(focused(), "xyz")
        began = time.monotonic()
        window.close()
        closed = lambda: aqt.dialogs._dialogs["NewEditCurrent"][1] is None  # noqa: E731
        while not closed() and time.monotonic() - began < 40:
            a_moment(0.05)
        lasted = time.monotonic() - began
        if lasted > 5:
            stood.append(round(lasted))
        if not closed():
            tell(processes())
            window.show()
            wait_for_condition(closed, timeout=20.0)
            a_moment(1.0)
        tell(f"{who}, {turn}: {lasted:.1f} s; {stored(anki_mw, note)}")
        anki_mw.reviewer.card = None
    tell(f"== {who}: {len(stood)} of {TURNS} over 5 s: {stood}")
