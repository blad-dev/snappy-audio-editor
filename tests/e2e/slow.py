"""A slow computer (`dev.py test-e2e --slow SEED`): now and then something stands still for a moment.

What stalls: a page, Anki's main thread before it takes a page's message or a finished job, the engine's messages on
their way in, a sound's events, and files on their way into the collection or the trash. Nothing is lost, and nothing
overtakes anything that it could not overtake on a real computer. So a failure is either a fault of ours or a scenario's
limit that is too tight.

The seed settles when each of them stalls and for how long. The computer's own speed still counts: the same seed brings
a failure back often, not always (`--slow SEED --times N` tries SEED, SEED+1, ...)."""

from __future__ import annotations

import importlib
import random
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any
from unittest.mock import patch

CHANCE = 0.25  # of a stall, each time
LONG = 0.2  # of the stalls
SHORT_MS, LONG_MS = (20, 150), (150, 700)
# While a page or Anki's main thread stands still, so does the user. These work beside them: only what they bring can
# come after the user has gone on, and it does so only when it takes longer than the next few steps.
BESIDE = ("engine", "disk")
BESIDE_MS = (200, 2500)

# Before the page's own scripts. A sound's events stay in their order, and each waits for the one before.
SOUND = """(() => {
  let state = %d;
  const next = () => { state = (state * 1103515245 + 12345) %% 2147483648; return state / 2147483648; };
  const lasts = () => next() >= %f ? 0 : next() < %f ? %d + next() * %d : %d + next() * %d;
  const known = new WeakMap(), due = new WeakMap(), add = EventTarget.prototype.addEventListener;
  const at = (audio, event) => {
    if (!known.has(event)) {
      known.set(event, Math.max(performance.now() + lasts(), due.get(audio) ?? 0));
      due.set(audio, known.get(event));
    }
    return known.get(event) - performance.now();
  };
  HTMLMediaElement.prototype.addEventListener = function (name, listener, ...rest) {
    if (!["ended", "pause", "play", "playing", "timeupdate"].includes(name) || typeof listener !== "function")
      return add.call(this, name, listener, ...rest);
    return add.call(this, name, (event) => { setTimeout(() => listener.call(this, event), at(this, event)); }, ...rest);
  };
})()"""


class Computer:
    def __init__(self, seed: int, chance: float) -> None:
        self.seed, self.chance = seed, chance
        self.stalls: list[tuple[float, str, float]] = []  # when, what, seconds
        self._lock = threading.Lock()
        self._random: dict[str, random.Random] = {}
        self._free_until: dict[str, float] = {}

    def lasts(self, what: str) -> float:
        """Seconds that it stands still now, mostly 0. Each has chances of its own, whatever the others do."""
        with self._lock:
            chance = self._random.setdefault(what, random.Random(f"{self.seed} {what}"))  # nosec B311
            if chance.random() >= self.chance:
                return 0.0
            span = BESIDE_MS if what in BESIDE else LONG_MS if chance.random() < LONG else SHORT_MS
            seconds = chance.uniform(*span) / 1000
            if what in BESIDE:  # for as long as it stood still it goes on: late, but a long queue is no slower for it
                if time.monotonic() < self._free_until.get(what, 0.0):
                    return 0.0
                self._free_until[what] = time.monotonic() + 2 * seconds
            self.stalls.append((time.monotonic(), what, seconds))
            return seconds

    def stall(self, what: str) -> None:
        if seconds := self.lasts(what):
            time.sleep(seconds)


now: Computer | None = None  # what was patched stays in the pages that were made meanwhile, and does nothing then


def _stall(what: str) -> None:
    if now is not None:
        now.stall(what)


@contextmanager
def computer(seed: int, addon: str, chance: float = CHANCE) -> Iterator[Computer]:
    """``addon``: the package's name in this Anki."""
    import aqt
    from anki.media import MediaManager
    from aqt.taskman import TaskManager
    from aqt.webview import AnkiWebPage, AnkiWebView
    from PyQt6.QtWebEngineCore import QWebEngineScript

    global now
    client = importlib.import_module(f"{addon}.engine_client").EngineClient
    evaluate, answer, on_main = AnkiWebView.evalWithCallback, AnkiWebView._onBridgeCmd, TaskManager.run_on_main
    take, make = client._take, AnkiWebPage.__init__

    def evaluated(self, js: str, cb: Any) -> None:
        # With a callback it is mostly a test that asks, many times a second.
        if now is not None and (cb is None or "setFields(" in js) and (seconds := now.lasts("page")):
            with suppress(RuntimeError):  # the page is gone
                end = f"performance.now() + {seconds * 1000:.0f}"
                self.page().runJavaScript(f"for (const end = {end}; performance.now() < end; );")
        evaluate(self, js, cb)

    def answered(self, cmd: str) -> Any:
        _stall("message")
        return answer(self, cmd)

    def later(self, closure: Any) -> None:
        def run() -> None:
            _stall("job")
            closure()

        on_main(self, run)

    def taken(self, message: Any) -> Any:
        _stall("engine")
        return take(self, message)

    def made(self, *args: Any, **kwargs: Any) -> None:
        make(self, *args, **kwargs)
        if now is None:
            return
        script, (low, high), (longer, longest) = QWebEngineScript(), SHORT_MS, LONG_MS
        numbers = (now.seed + 1, now.chance, LONG, longer, longest - longer, low, high - low)
        script.setSourceCode(SOUND % numbers)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.scripts().insert(script)

    def on_disk(work: Any) -> Any:
        def done(self, *args: Any, **kwargs: Any) -> Any:
            _stall("disk")
            return work(self, *args, **kwargs)

        return done

    # A test that replaced one of them in this very object leaves its original there, which would hide ours.
    for name in ("add_file", "trash_files"):
        vars(aqt.mw.col.media).pop(name, None)
    now = Computer(seed, chance)
    with (
        patch.object(AnkiWebView, "evalWithCallback", evaluated),
        patch.object(AnkiWebView, "_onBridgeCmd", answered),
        patch.object(TaskManager, "run_on_main", later),
        patch.object(client, "_take", taken),
        patch.object(MediaManager, "add_file", on_disk(MediaManager.add_file)),
        patch.object(MediaManager, "trash_files", on_disk(MediaManager.trash_files)),
        patch.object(AnkiWebPage, "__init__", made),
    ):
        try:
            yield now
        finally:
            now = None
