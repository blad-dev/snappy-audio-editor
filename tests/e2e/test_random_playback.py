"""Someone who presses Play and Pause, selects and moves the cursor in no sensible order, at every speed, while the page
now and then stands still. All the time the button, the browser's sound, the line in the graph and the selection agree.

The page does it by itself, so that a click comes within a few ms of the one before. Repeatable: a failure names its
seed, its last steps and the moments around it. ``SNAPPY_RANDOM_SEEDS=1-20`` tries others.
"""

from __future__ import annotations

import json
import os

import pytest

from tests.e2e.cursor_helpers import pointer_js, real_clip, real_mp3
from tests.e2e.editor_helpers import basic_audio_note, button_selector, open_editor
from tests.e2e.graph_helpers import click_graph_and_wait
from tests.e2e.helpers import run_js, wait_for_js_condition
from tests.e2e.playback_helpers import configure, stop_audio, trusted_click, wait_for_playback

SECONDS = 8
FIRST, _, LAST = os.environ.get("SNAPPY_RANDOM_SEEDS", "1-1").partition("-")
SPEEDS = (25, 100, 300, 1600)
SEEDS = range(int(FIRST), int(LAST or FIRST) + 1)
# One seed at every speed; of many, as at night, each has the next one.
RUNS = [(seed, speed) for seed in SEEDS for speed in (SPEEDS if len(SEEDS) < 8 else [SPEEDS[seed % len(SPEEDS)]])]

# A rule is broken once so many looks in a row, over so many ms, have found it broken: what is just changing may differ.
WATCH = """
(async () => {
  const T = window.__snappyTest, rate = %(rate)s, random = ((a) => () => {
    a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32; })(%(seed)s);
  const steps = [], looks = [], broken = new Map(), wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const began = performance.now(), now = () => Math.round(performance.now() - began);
  const button = (ord) => document.querySelector(`.sae-controls[data-sae-ord="${ord}"] [data-sae-command="play"]`);
  let fault = null, played = 0;
  const rule = (name, isBroken, ms, count = 12) => {
    if (!isBroken) return broken.delete(name);
    const seen = broken.get(name) ?? { since: performance.now(), count: 0 };
    seen.count += 1;
    broken.set(name, seen);
    if (seen.count >= count && performance.now() - seen.since >= ms) fault ??= name;
  };
  const look = () => {
    const both = [0, 1].map((ord) => ({ ord, audio: T.audio(ord), ...T.playback(ord), graph: T.graph(ord) }));
    for (const { ord, audio, state, label, pause, graph } of both) {
      if (!audio) continue;
      const at = audio.currentTime * 1000, sounds = !audio.paused && !audio.seeking && audio.readyState > 2;
      looks.push([now(), ord, state, label, Math.round(at), audio.paused, audio.ended, Math.round(graph.cursorMs),
        graph.selection]);
      if (sounds) played += 1;
      const part = graph.selection, plays = sounds && state === "playing";
      rule(`${ord}: the button says ${label} while ${state}`, (label === "Pause") !== (state === "playing"), 0, 2);
      rule(`${ord}: sounds while ${state}`, state !== "playing" && !audio.paused, 200);
      rule(`${ord}: says that it plays, and is silent`, state === "playing" && audio.paused, 1500 + 1000 * pause);
      rule(`${ord}: plays before the selection`, plays && part && at < part.startMs - 40, 60, 4);
      rule(`${ord}: plays after the selection`, plays && part && at > part.endMs + 40, 400);
      const far = Math.abs(graph.cursorMs - at) > 60 + 60 * rate;
      rule(`${ord}: the line is not where the sound is`, plays && far, 400);
      rule(`${ord}: plays at another speed`, sounds && Math.abs(audio.playbackRate - rate) > 0.001, 200);
    }
    rule("both sound at once", both.every(({ audio }) => audio && !audio.paused), 200);
    if (looks.length > 80) looks.splice(0, 20);
  };
  const timer = setInterval(look, 8);
  const drag = { %(drag)s };
  const does = {
    play: (ord) => button(ord).click(),
    twice: async (ord) => { button(ord).click(); await wait(random() * 40); button(ord).click(); },
    select: (ord) => { const a = random() * 0.8, b = a + 0.08 + random() * (0.9 - a);
      drag.down(ord, a, true); drag.move(ord, b, true); drag.up(ord, b, true);
      return `${a.toFixed(3)} to ${b.toFixed(3)}`; },
    cursor: (ord) => { const a = random(); drag.down(ord, a, false); drag.up(ord, a, false); return a.toFixed(3); },
    hold: async (ord) => { const a = random();
      drag.down(ord, a, false); await wait(random() * 200); drag.up(ord, a, false); },
    repeat: (ord) => { const root = document.querySelector(`.sae-controls[data-sae-ord="${ord}"]`);
      root.querySelector('[data-sae-menu="play"]').click(); document.querySelector("[data-sae-repeat]")?.click();
      root.querySelector('[data-sae-menu="play"]').click(); },
    stall: () => { const ms = random() * 700, until = performance.now() + ms;
      while (performance.now() < until);
      return Math.round(ms); },
    // Around the end of a pass: the page may not have heard yet that the sound is over.
    atTheEnd: async (ord) => {
      if (random() < 0.7) does.select(ord);
      if (T.playback(ord).state !== "playing") button(ord).click();
      const left = () => {
        const { selection, durationMs } = T.graph(ord), audio = T.audio(ord);
        return audio.paused ? Infinity : ((selection?.endMs ?? durationMs) - audio.currentTime * 1000) / rate;
      };
      for (let i = 0; i < 300 && left() > 60; i += 1) await wait(5);
      const until = performance.now() + left() - 20 + random() * 120;
      if (until < performance.now() + 1000) while (performance.now() < until);
      button(ord).click();
      await wait(random() * 300);
      const { ended, currentTime } = T.audio(ord), { state } = T.playback(ord);
      button(ord).click();
      await wait(150); // to be heard
      return [state, ended, Math.round(currentTime * 1000), T.graph(ord).selection];
    },
    stallThenPlay: (ord) => { const said = does.stall(); button(ord).click(); return said; },
  };
  const names = ["play", "play", "play", "twice", "select", "select", "cursor", "hold", "repeat", "stall",
    "stallThenPlay", "atTheEnd", "atTheEnd", "atTheEnd"];
  // At 25 %% of the speed on a slow Mac one step can take 7 s: then longer, for as many steps as anywhere.
  while (!fault && (now() < %(ms)s || (steps.length < 6 && now() < 3 * %(ms)s))) {
    const name = names[Math.floor(random() * names.length)], ord = random() < 0.8 ? 0 : 1;
    const step = [now(), name, ord];
    steps.push(step);
    step.push(await does[name](ord));
    await wait(random() < 0.6 ? random() * 60 : random() * 900);
  }
  clearInterval(timer);
  window.__watched = { fault, played, steps: steps.slice(-12), count: steps.length, looks: looks.slice(-30) };
})()
"""


def _pointer(kind: str) -> str:
    """``kind`` at a place that the page chooses."""
    plot = {
        ord_: pointer_js(kind, 0.123, shift=True, ord_=ord_)
        .replace("* 0.123", "* ratio")
        .replace("shiftKey: true", "shiftKey: shift")
        for ord_ in (0, 1)
    }
    return f"{kind}: (ord, ratio, shift) => {{ if (ord === 0) {{ {plot[0]} }} else {{ {plot[1]} }} }}"


@pytest.mark.parametrize(("seed", "speed"), RUNS)
def test_button_sound_line_and_selection_agree_whatever_is_pressed(anki_mw, seed: int, speed: int) -> None:
    first, second = real_clip(anki_mw), real_mp3(anki_mw)
    note = basic_audio_note(anki_mw, first.name)
    note.fields[1] = f"[sound:{second.name}]"
    anki_mw.col.update_note(note)
    configure(anki_mw, repeat_playback_by_default=False, repeat_pause_seconds=0.1, playback_speed_percent=speed)
    editor, parent = open_editor(anki_mw, note)
    try:
        for ord_ in (0, 1):
            click_graph_and_wait(editor, ord_=ord_)
            trusted_click(editor, button_selector("play", ord_))  # a real click lets the page play from now on
            wait_for_playback(editor, lambda state: state["state"] == "playing", ord_)
        drag = ", ".join(_pointer(kind) for kind in ("down", "move", "up"))
        run_js(editor.web, WATCH % {"rate": speed / 100, "seed": seed, "drag": drag, "ms": SECONDS * 1000})
        watched = wait_for_js_condition(editor.web, "window.__watched ?? null", timeout=3 * SECONDS + 20)
        told = "\n".join([*map(json.dumps, watched["steps"]), "", *map(json.dumps, watched["looks"])])
        assert watched["fault"] is None, f"seed {seed}, {speed} %: {watched['fault']}\n{told}"
        print(f"{watched['count']} steps, {watched['played']} looks at a sound", watched["steps"])
        assert watched["count"] > 4 and watched["played"] > 20
    finally:
        for ord_ in (0, 1):
            stop_audio(editor, ord_)
        editor.set_note(None)
        parent.close()
