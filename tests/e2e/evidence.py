"""What the pages and the engine were like when a scenario failed: conftest.py writes it below the failure, into
failures.txt. GitHub keeps it with the run, so that a failure seen once can be explained.

Most scenarios take the note away and close their window in a ``finally``, before pytest knows of the failure. So the
look is taken at the first thing that is done to a page or a window while the scenario's exception is on its way."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication

PATIENCE = 2.0  # seconds for all pages together
WIDEST = 1000  # pixels of a picture
PICTURES = 60  # in one run, for one where everything fails
FOLDER = Path(__file__).resolve().parents[2] / "e2e-artifacts" / "pictures"
LAST: deque[tuple[float, str, str]] = deque(maxlen=120)  # what Python and the pages said to each other
STEPS: deque[tuple[float, str, str]] = deque(maxlen=600)  # what happened in the pages (event_log.js)
_early: tuple[BaseException, str] | None = None  # the exception that was on its way, and what was seen then
_looking = False
_left: list[tuple[Any, str]] = []  # the windows that were there after the last scenario, and whose they are

PAGE = r"""(() => {
  const short = (text, most) => (text ?? "").replace(/\s+/g, " ").trim().slice(0, most);
  const name = (node) =>
    node.dataset?.saeCommand ?? node.dataset?.saeMenu ?? node.dataset?.testid ?? (node.id || node.tagName);
  const bars = Array.from(document.querySelectorAll(".sae-controls"));
  return JSON.stringify({
    page: location.pathname, "loaded for ms": Math.round(performance.now()), ready: document.readyState,
    shown: document.visibilityState, focus: document.hasFocus() ? name(document.activeElement ?? document.body) : "no",
    "our script": typeof window.__snappy !== "undefined", "events that wait for it": window.__snappyE?.length ?? 0,
    toolbars: bars.map((bar) => {
      const ord = Number(bar.dataset.saeOrd);
      const buttons = Array.from(bar.querySelectorAll("button"));
      return {
        ord, source: bar.dataset.saeSource, busy: bar.dataset.busy,
        says: short(bar.querySelector(".sae-status")?.textContent, 300),
        locked: buttons.filter((each) => each.disabled).map(name).join(", "),
        free: buttons.filter((each) => !each.disabled).length,
        playback: window.__snappyTest?.playback(ord) ?? null,
      };
    }),
    text: short(document.body?.innerText, bars.length ? 200 : 600),
  });
})()"""


def _short(text: str, most: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else f"{text[:most]}… ({len(text)} characters)"


def stay_offline() -> None:
    """This Anki asks AnkiWeb for no updates of its add-ons. It asks on the thread that stores notes, so with a slow
    network it stores nothing until the answer comes (ankitects/anki#6209). Anki 25.09 has no setting for it."""
    from aqt.main import AnkiQt

    def nothing_new(_self: Any, on_done: Callable[[list[Any]], None] | None = None) -> None:
        if on_done:
            on_done([])

    AnkiQt.maybe_check_for_addon_updates = nothing_new


def listen() -> None:
    """Anki's pages, from now on: the last things said are kept."""
    from aqt.webview import AnkiWebView
    from PyQt6.QtWidgets import QWidget

    evaluate, answer = AnkiWebView.evalWithCallback, AnkiWebView._onBridgeCmd
    close, hide = QWidget.close, QWidget.hide  # Anki hides the editor when its note is taken away

    def with_note(self, js: str, cb: Any) -> None:
        _look_before_cleaning_up()
        if cb is None or "setFields(" in js:  # the others are what a test asks, many times a second
            LAST.append((time.monotonic(), "Python -> page", js))
        evaluate(self, js, cb)

    def answered(self, cmd: str) -> Any:
        LAST.append((time.monotonic(), "page -> Python", cmd))
        return answer(self, cmd)

    def closed(self) -> bool:
        _look_before_cleaning_up()
        return close(self)

    def hidden(self) -> None:
        _look_before_cleaning_up()
        hide(self)

    AnkiWebView.evalWithCallback, AnkiWebView._onBridgeCmd = with_note, answered  # type: ignore[method-assign]
    QWidget.close, QWidget.hide = closed, hidden  # type: ignore[method-assign]


def step(message: str) -> bool:
    """Whether a page's word on its console is one of event_log.js. Its time is the page's: Python may hear it late."""
    found = re.match(r"EVENT (\d+) (.*)", message, re.DOTALL)
    if found:
        STEPS.append((time.monotonic() - time.time() + int(found[1]) / 1000, "page", found[2]))
    return found is not None


def _of_the_test(error: BaseException, test: str) -> bool:
    """Whether it has left the scenario's own function, or is on its way out: not one that a helper or the add-on
    deals with."""
    name, trace = test.rpartition("::")[2].partition("[")[0].partition("#")[0], error.__traceback__
    while trace is not None:
        code = trace.tb_frame.f_code
        if code.co_name == name and name and Path(code.co_filename).name == test.partition("::")[0].rpartition("/")[2]:
            return True
        trace = trace.tb_next
    return False


def _look_before_cleaning_up() -> None:
    global _early
    error = sys.exception()
    if error is None or _looking or (_early is not None and _early[0] is error):
        return
    test = os.environ.get("PYTEST_CURRENT_TEST", "").rpartition(" (")[0]
    if _of_the_test(error, test):
        _early = (error, collect(test, FOLDER))


def told(test: str, error: BaseException | None) -> str:
    """For conftest.py, once pytest knows of the failure."""
    global _early
    seen, _early = _early, None
    while seen is not None and error is not None:
        if seen[0] is error:
            return seen[1]
        error = error.__context__
    return collect(test, FOLDER)


def remember(test: str) -> None:
    """At the end of ``test``: the windows that are still there. What fails later may fail because of them."""
    import aqt

    there = [each for each in QApplication.topLevelWidgets() if each.isVisible()]
    there += [window for _creator, window in aqt.dialogs._dialogs.values() if window is not None]
    STEPS.clear()
    known = {id(window): (window, by) for window, by in _left}
    _left[:] = [known.get(id(window), (window, test)) for window in {id(each): each for each in there}.values()]
    _left[:] = [(window, by) for window, by in _left if window is not aqt.mw]


def _left_by_others(test: str) -> list[str]:
    from PyQt6 import sip

    return [
        f"LEFT OPEN by {by}: {type(window).__name__}" + (", deleted since" if sip.isdeleted(window) else "")
        for window, by in _left
        if by != test
    ]


def _pages() -> list[str]:
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    def matters(view: Any) -> bool:
        """Shown, or in a window that is: Anki hides a page until it has loaded, which may be what went wrong."""
        return view.isVisible() or (getattr(view, "_domDone", None) is False and view.window().isVisible())

    views = [each for each in QApplication.allWidgets() if isinstance(each, QWebEngineView) and matters(each)]
    found: dict[int, str] = {}
    for number, view in enumerate(views):
        page = view.page()
        if page is not None:  # not by way of Anki's eval, which waits until the page has said that it is there
            page.runJavaScript(PAGE, lambda value, number=number: found.__setitem__(number, value or "nothing"))
    end = time.monotonic() + PATIENCE
    while len(found) < len(views) and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)
    lines = []
    for number, view in enumerate(views):
        waiting = len(getattr(view, "_pendingActions", ()))
        lines.append(
            f"page in {type(view.window()).__name__} {view.window().windowTitle()!r}, "
            f"told Anki that it is there: {getattr(view, '_domDone', None)}, scripts that wait for that: {waiting}"
        )
        page = view.page()
        if not view.isVisible() and page is not None:
            lines.append(
                f"  not shown yet, {'loading' if page.isLoading() else 'not loading'}, "
                f"address: {page.url().path() or 'none'}, wanted: {page.requestedUrl().path() or 'none'}, "
                f"its process: {page.renderProcessPid() or 'none'}"
            )
        if number not in found:
            lines.append(f"  no answer within {PATIENCE} s")
            continue
        try:
            state = json.loads(found[number])
        except ValueError:
            lines.append(f"  {found[number]}")
            continue
        bars = state.pop("toolbars")
        lines.append("  " + ", ".join(f"{key}: {value}" for key, value in state.items()))
        for bar in bars:
            lines.append("  toolbar " + ", ".join(f"{key}: {value}" for key, value in bar.items() if value != ""))
    return lines or ["no page is shown"]


def _server() -> list[str]:
    """Whether Anki's own server, from which its pages come, has a thread left for a request."""
    import aqt

    server = getattr(getattr(aqt.mw, "mediaServer", None), "server", None)
    work = getattr(server, "task_dispatcher", None)
    if work is None:
        return ["Anki's server: none"]
    return [f"Anki's server: {work.active_count} of {len(work.threads)} threads busy, {len(work.queue)} requests wait"]


def _anki() -> list[str]:
    """Whether Anki is storing something, for how long, and where its threads are: its timers wait until then."""
    from aqt import mw

    if mw is None or not mw.progress.busy():
        return []
    since = time.monotonic() - getattr(mw.progress, "_firstTime", time.monotonic())
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    lines = [f"Anki is busy since {since:.1f} s, {mw.progress._levels} deep"]
    for ident, frame in sys._current_frames().items():
        if ident == threading.get_ident():
            continue
        where = " < ".join(
            f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_stack(frame)[:-7:-1]
        )
        lines.append(f"thread {names.get(ident, ident)}: {where}")
    return lines


def _engine() -> list[str]:
    # Under the number AnkiWeb gives it, or its own name (scripts/fresh_install.py).
    names = [name for name in list(sys.modules) if re.fullmatch(r"(\d+|snappy_audio_editor)\.runtime", name)]
    runtime: Any = sys.modules[names[0]] if names else None
    if runtime is None:
        return ["engine: the add-on is not loaded"]
    client = runtime._client
    if client is None:
        return [f"engine: not asked for yet; {runtime.engine_note() or 'nothing against it'}"]
    process = client.process
    jobs = ", ".join(request.method for request in list(client._pending.values())) or "none"
    ended = "never started" if process is None else f"process {process.pid}, ended with {process.poll()}"
    return [f"engine: {client.state}, {ended}, open jobs: {jobs}; {runtime.engine_note() or 'nothing against it'}"]


def _slowness(moment: float) -> list[str]:
    slow: Any = sys.modules.get("tests.e2e.slow")
    if slow is None or slow.now is None:
        return []
    stalls = slow.now.stalls[-15:]
    last = ", ".join(f"{at - moment:+.3f} s {what} {seconds * 1000:.0f} ms" for at, what, seconds in stalls)
    return [f"slow computer: --slow {slow.now.seed}; stood still last: {last or 'nothing'}"]


def _windows(test: str, folder: Path) -> list[str]:
    windows = [each for each in QApplication.topLevelWidgets() if each.isVisible() and each.width() > 1]
    active, lines = QApplication.activeWindow(), []
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"\W+", "-", test.rpartition("/")[2]).strip("-")[:90]
    for window in windows[:4]:
        line = f"window {type(window).__name__} {window.windowTitle()!r}{', active' if window is active else ''}"
        if len(list(folder.glob("*.png"))) < PICTURES:
            taken = window.grab()
            if taken.width() > WIDEST:
                taken = taken.scaledToWidth(WIDEST, Qt.TransformationMode.SmoothTransformation)
                taken.setDevicePixelRatio(1)
            number = 1
            while (path := folder / f"{slug}-{number}.png").exists():
                number += 1
            if taken.save(str(path)):
                line += f", picture {path.name}"
        lines.append(line)
    return lines


def _on_the_mac_screen() -> list[str]:
    """The windows of every program from the front to the back, of which macOS tells the owner and the place."""
    import ctypes
    import plistlib

    core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    graphics.CGWindowListCopyWindowInfo.restype = ctypes.c_void_p
    core.CFPropertyListCreateData.restype = ctypes.c_void_p
    core.CFDataGetBytePtr.restype = ctypes.c_void_p
    core.CFDataGetLength.restype = ctypes.c_long
    found = ctypes.c_void_p(graphics.CGWindowListCopyWindowInfo(1, 0))  # those on the screen
    data = ctypes.c_void_p(core.CFPropertyListCreateData(None, found, 100, 0, None))  # as XML
    rows = plistlib.loads(ctypes.string_at(core.CFDataGetBytePtr(data), core.CFDataGetLength(data)))
    lines = []
    for row in rows[:25]:
        place = [int(row["kCGWindowBounds"][side]) for side in ("X", "Y", "Width", "Height")]
        lines.append(f"on the screen: {row.get('kCGWindowOwnerName')}, layer {row['kCGWindowLayer']}, {place}")
    return lines


def _screen(test: str, folder: Path) -> list[str]:
    """GitHub's Mac: what covers our window, such as a message of the system, is on no picture of the window."""
    if sys.platform != "darwin" or "CI" not in os.environ:
        return []
    slug = re.sub(r"\W+", "-", test.rpartition("/")[2]).strip("-")[:90]
    path = folder / f"{slug}-screen.png"
    if not path.exists():
        subprocess.run(["screencapture", "-x", "-C", str(path)], capture_output=True, timeout=10, check=False)
    at = QCursor.pos()
    seen = [
        f"{type(each).__name__} {each.geometry().getRect()}"
        for each in QApplication.topLevelWidgets()
        if each.isVisible()
    ]
    return [
        f"screen: pointer at {at.x()}, {at.y()}; {'; '.join(seen)}; picture {path.name if path.exists() else 'refused'}"
    ]


def _said(now: float) -> list[str]:
    """Times from the failure on; what is above 0 came while this looked."""
    steps = sorted([*LAST, *STEPS], key=lambda each: each[0])
    return [f"{at - now:+.3f} s {who}: {_short(what)}" for at, who, what in steps if what.strip()]


def collect(test: str, folder: Path) -> str:
    """Never raises: the failure itself counts."""
    if QApplication.instance() is None:
        return "Anki has not started"
    global _looking
    now, _looking = time.monotonic(), True
    lines: list[str] = []
    for name, look in (
        ("windows of others", lambda: _left_by_others(test)),
        ("Anki", _anki),
        ("engine", lambda: _engine()),
        ("slow computer", lambda: _slowness(now)),
        ("server", _server),
        ("pages", _pages),
        ("windows", lambda: _windows(test, folder)),
        ("screen", lambda: _screen(test, folder)),
        ("programs", lambda: _on_the_mac_screen() if sys.platform == "darwin" and "CI" in os.environ else []),
        ("said last", lambda: _said(now)),
    ):
        try:
            lines += look()
        except Exception as error:
            lines.append(f"{name}: not known, {type(error).__name__}: {error}")
    _looking = False
    return "\n".join(lines)
