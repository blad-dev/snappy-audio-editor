"""What a user waits for in the original add-on. all_systems.py runs this file as one of its tests."""

import json
import os
import statistics
import time
from pathlib import Path

import aqt
from aqt import gui_hooks
from e2e.browser_workflow_helpers import add_basic_audio_note, close_browser
from e2e.editor_graph_helpers import _graph_state_js
from e2e.editor_note_helpers import _button_selector, _configure_ffmpeg, _open_editor, _sound_filename
from e2e.helpers import click_selector, generate_tone, wait_for_condition

TIMES = 10
CONTROLS = "!!document.querySelector('.aqe-controls [data-aqe-command]')"
# The longest pause of the page. It beats only while it measures, and what the last time left is collected before.
HEARTBEAT = """(() => {
  if (!window.__hb) {
    const channel = new MessageChannel();
    window.__hb = {last: 0, longest: 0, on: false, beating: false, beat: () => channel.port2.postMessage(0)};
    channel.port1.onmessage = () => {
      const now = performance.now();
      if (__hb.on) __hb.longest = Math.max(__hb.longest, now - __hb.last);
      __hb.last = now;
      __hb.beating = __hb.on;
      if (__hb.on) setTimeout(__hb.beat, 0);
    };
  }
  window.gc?.();
  __hb.longest = 0; __hb.last = performance.now(); __hb.on = true;
  if (!__hb.beating) { __hb.beating = true; __hb.beat(); }
  return 1;
})()"""
PLAYING = """(() => { window.__p = {};
  document.addEventListener('click', () => { __p.click ??= performance.now(); }, true);
  document.addEventListener('playing', () => { __p.playing ??= performance.now(); }, true); return 1; })()"""


def value(web, js):
    out = []
    web.evalWithCallback(js, out.append)
    end = time.perf_counter() + 30
    while not out and time.perf_counter() < end:  # without a pause: each millisecond counts
        aqt.QApplication.processEvents()
    assert out, js
    return out[0]


def until(web, js, accept=bool, seconds=30):
    """Milliseconds until the page says so."""
    start = time.perf_counter()
    while not accept(value(web, js)):
        assert time.perf_counter() - start < seconds, js
    return (time.perf_counter() - start) * 1000


def settle(seconds):
    end = time.perf_counter() + seconds
    wait_for_condition(lambda: time.perf_counter() > end, timeout=seconds + 5, message="settle")


def test_waits(anki_mw, ffmpeg_config):
    media = Path(anki_mw.col.media.dir())
    notes = []
    for i in range(TIMES):
        generate_tone(ffmpeg_config, media / f"waits_{i}.mp3", duration_s=3)
        notes.append(add_basic_audio_note(anki_mw, (f"waits_{i}.mp3",)))
    _configure_ffmpeg(anki_mw, ffmpeg_config, show_graph_by_default=False)

    query = "nid:" + ",".join(str(note.id) for note in notes[:6])
    browser = aqt.dialogs.open("Browser", anki_mw, search=(query,))
    browser.show()
    wait_for_condition(lambda: browser.isVisible() and browser.table.len() == 6, timeout=30, message="browser")
    web = browser.editor.web
    hooks = gui_hooks.editor_will_load_note
    ours = [
        hook for hook in list(hooks._hooks) if "on_editor_will_load_note" in getattr(hook, "__qualname__", str(hook))
    ]
    assert ours

    def switch(count):
        rows = []
        for k in range(count):
            value(web, HEARTBEAT)
            note = notes[k % 6]
            browser.table.select_single_card(note.card_ids()[0])
            wait_for_condition(
                lambda n=note: browser.editor.note and browser.editor.note.id == n.id, timeout=30, message="card"
            )
            settle(0.6)
            rows.append(value(web, "(() => { __hb.on = false; return __hb.longest; })()"))
        return statistics.median(rows[3:])

    for hook in ours:
        hooks.remove(hook)
    alone = switch(13)
    for hook in ours:
        hooks.append(hook)
    freeze = switch(23) - alone
    close_browser(browser)

    found = {"graph": [], "faster": [], "play": []}
    for note in notes:
        editor, parent = _open_editor(anki_mw, note)
        web = editor.web
        until(web, CONTROLS)
        settle(0.5)
        value(web, PLAYING)
        click_selector(web, _button_selector("aqe:play"), timeout=10)
        until(web, "!!__p.playing")
        found["play"].append(value(web, "__p.playing - __p.click"))
        settle(0.3)
        start = time.perf_counter()
        click_selector(web, '[data-testid="aqe-button-0-graph"]', timeout=10)
        until(web, _graph_state_js(), lambda s: bool(s) and (s.get("durationMs") or 0) > 0 and not s.get("loading"))
        found["graph"].append((time.perf_counter() - start) * 1000)
        settle(0.3)
        before = _sound_filename(note.fields[0])
        start = time.perf_counter()
        click_selector(web, _button_selector("aqe:faster"), timeout=10)
        while _sound_filename(anki_mw.col.get_note(note.id).fields[0]) == before:
            aqt.QApplication.processEvents()
            assert time.perf_counter() - start < 30, "no new file"
        found["faster"].append((time.perf_counter() - start) * 1000)
        editor.set_note(None)
        parent.close()
    result = {what: statistics.median(times) for what, times in found.items()} | {"freeze": freeze}
    Path(os.environ["AQE_MEASURE_OUT"]).write_text(json.dumps(result), encoding="utf-8")
