"""Not for the add-on (branch check/hidden-page only): the page process gets hardly any time once its window is hidden."""

from __future__ import annotations

import os
import random
import signal
import subprocess
import threading
import time

import aqt
import pytest
from aqt import gui_hooks
from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtTest import QTest

from tests.e2e.editor_helpers import activate, basic_audio_note, focused, wait_for_single_controls
from tests.e2e.helpers import run_js, wait_for_js_condition
from tests.e2e.playback_helpers import configure
from tests.e2e.test_hidden_page import tell
from tests.e2e.test_new_editor_workflow import a_moment, begin_exchange, stored, tone

LOG = """{ const n = __snappyN, put = (...a) => window.pycmd('zz:' + [Math.round(performance.now()), ...a].join(' '));
const text = () => { try { return n.anki.getNoteInfo().fields[1] } catch { return '?' } };
const state = () => `text=${text()} held=${n.held && n.held.length} waiting=${n.waiting} passing=${n.passing} unsaved=${n.unsaved}`;
for (const name of ['holding','release','finish','others','reread','store']) { const old = n[name];
  n[name] = function (...a) { put(name, 'begins', state()); const r = old.apply(this, a); r.then((v) => put(name, 'ends', v, state())); return r; }; }
const set = n.anki.setFields; n.anki.setFields = (...a) => { put('setFields', JSON.stringify(a[1]?.[1]), state()); return set(...a); };
document.addEventListener('input', () => setTimeout(() => put('input', state()), 0), true);
document.addEventListener('visibilitychange', () => put(document.visibilityState, state()));
const tell = window.bridgeCommand; window.bridgeCommand = (m, ...r) => { put('says', String(m).slice(0, 40), state()); return tell(m, ...r); }; }"""


def renderers() -> list[int]:
    """Our own page processes: children of this very process."""
    told = subprocess.run(["ps", "-eo", "pid,ppid,args"], capture_output=True, text=True, check=True).stdout.splitlines()[1:]
    rows = [(int(a), int(b), c) for a, b, c in (line.split(None, 2) for line in told)]
    family, grown = {os.getpid()}, True
    while grown:
        more = {pid for pid, parent, _ in rows if parent in family} - family
        family |= more
        grown = bool(more)
    return [pid for pid, _, args in rows if pid in family and "--type=renderer" in args]


class Starver(QObject):
    def __init__(self, stop: float, go: float) -> None:
        super().__init__()
        self.stop, self.go, self.over = stop, go, threading.Event()

    def eventFilter(self, _web, event):  # noqa: N802
        if event.type() == QEvent.Type.Hide:
            pids = renderers()
            threading.Thread(target=self.starve, args=(pids,), daemon=True).start()
        return False

    def starve(self, pids: list[int]) -> None:
        def each(what: int) -> None:
            for pid in pids:
                try:
                    os.kill(pid, what)
                except ProcessLookupError:
                    pass

        try:
            while not self.over.is_set():
                each(signal.SIGSTOP)
                self.over.wait(self.stop * random.uniform(0.5, 1.5))
                each(signal.SIGCONT)
                time.sleep(self.go)
        finally:
            each(signal.SIGCONT)


@pytest.mark.parametrize("turn", range(int(os.environ.get("TURNS", "6"))))
@pytest.mark.parametrize("stop", [1.0])
def test_starved(anki_mw, stop: float, turn: int) -> None:
    configure(anki_mw)
    heard: list[str] = []

    def hears(handled, message, _context):
        if not message.startswith("zz:"):
            return handled
        heard.append(message[3:])
        return (True, None)

    gui_hooks.webview_did_receive_js_message.append(hears)
    starver = Starver(stop, 0.01)
    try:
        name = tone(anki_mw, f"starved_{int(stop * 10)}_{turn}.wav")
        note = basic_audio_note(anki_mw, name)
        anki_mw.reviewer.card = note.cards()[0]
        window = aqt.dialogs.open("NewEditCurrent", anki_mw)
        editor = window.editor
        loaded = "(() => { try { return getNoteInfo().id } catch { return null } })()"
        wait_for_js_condition(editor.web, loaded, lambda now: now == str(note.id), timeout=15.0)
        wait_for_single_controls(editor, name, timeout=15.0)
        a_moment(0.7)
        activate(editor)
        run_js(editor.web, "focusField(1)")
        a_moment(0.7)
        run_js(editor.web, LOG)
        begin_exchange(editor)
        editor.web.installEventFilter(starver)
        QTest.keyClicks(focused(), "xyz")
        began = time.monotonic()
        window.close()
        while aqt.dialogs._dialogs["NewEditCurrent"][1] is not None and time.monotonic() - began < 60:
            a_moment(0.05)
        lasted = time.monotonic() - began
    finally:
        starver.over.set()
        gui_hooks.webview_did_receive_js_message.remove(hears)
        anki_mw.reviewer.card = None
    a_moment(0.5)
    now = stored(anki_mw, note)
    tell(f"stop {stop}, {turn}: {lasted:.1f} s; {now[1]}")
    if now[1] != "Backxyz":
        tell("\n".join("    " + line for line in heard))
    assert lasted < 60
