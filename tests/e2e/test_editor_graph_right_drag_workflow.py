"""The right button drags the zoomed graph and, with Shift, the selection (SPEC C66): with a real mouse in the page, as
only that shows when the menu's event comes."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from tests.e2e.cursor_helpers import is_range, open_real_graph_editor, real_clip, shift_drag, wait_for_graph
from tests.e2e.editor_helpers import activate
from tests.e2e.helpers import run_js, wait_for_js, wait_for_js_condition

MENU = "document.querySelectorAll('.sae-menu [role^=menuitem]').length"
VIEW = "(({ viewportStartMs: startMs, viewportEndMs: endMs }) => ({ startMs, endMs }))(window.__snappyTest.graph(0))"


class RightButton:
    def __init__(self, editor, *, shift: bool = False) -> None:
        self.web = editor.web
        self.keys = Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier

    def at(self, ratio: float) -> QPoint:
        plot = "document.querySelector('[data-testid=\"sae-graph-plot-0\"]').getBoundingClientRect()"
        axis = "window.__snappyTest.graph(0).plot"
        x, y = wait_for_js(self.web, f"[{axis}.left + {axis}.width * {ratio}, {plot}.top + 60]")
        return QPoint(round(x), round(y))

    def send(self, kind: QEvent.Type, ratio: float) -> None:
        point = self.at(ratio)
        widget = self.web.childAt(point) or self.web
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.RightButton
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.RightButton
        event = QMouseEvent(
            kind,
            QPointF(widget.mapFrom(self.web, point)),
            QPointF(self.web.mapToGlobal(point)),
            button,
            held,
            self.keys,
        )
        QApplication.sendEvent(widget, event)
        QTest.qWait(60)

    def press(self, ratio: float) -> None:
        self.send(QEvent.Type.MouseButtonPress, ratio)

    def move(self, ratio: float) -> None:
        self.send(QEvent.Type.MouseMove, ratio)

    def release(self, ratio: float) -> None:
        self.send(QEvent.Type.MouseButtonRelease, ratio)


@pytest.fixture
def editor(anki_mw):
    editor, parent, _track = open_real_graph_editor(anki_mw, real_clip(anki_mw))
    activate(editor)
    yield editor
    editor.set_note(None)
    parent.close()


def test_it_drags_the_view_and_a_click_still_opens_the_menu(editor) -> None:
    length = wait_for_graph(editor, lambda _state: True)["durationMs"]
    run_js(editor.web, f"window.__snappyTest.setViewport(0, {length / 4}, {length * 3 / 4})")
    mouse = RightButton(editor)
    mouse.press(0.5)
    for ratio in (0.45, 0.4, 0.3):
        mouse.move(ratio)
    moved = (length * 0.35, length * 0.85)
    wait_for_js_condition(editor.web, VIEW, lambda view: is_range(view, *moved, length / 100))
    mouse.release(0.3)
    QTest.qWait(300)
    assert wait_for_js(editor.web, MENU) == 0
    state = wait_for_graph(editor, lambda _state: True)
    assert is_range(state["selection"], 0, length)
    assert is_range(wait_for_js(editor.web, VIEW), *moved, length / 100)

    mouse.press(0.5)
    mouse.release(0.5)
    wait_for_js_condition(editor.web, MENU, lambda items: items > 0)


def test_with_shift_it_drags_the_selection(editor) -> None:
    length = wait_for_graph(editor, lambda _state: True)["durationMs"]
    shift_drag(editor, 0.25, 0.5)
    wait_for_graph(editor, lambda state: is_range(state["selection"], length / 4, length / 2, 10))
    mouse = RightButton(editor, shift=True)
    mouse.press(0.3)
    mouse.move(0.4)
    mouse.move(0.6)
    mouse.release(0.6)
    state = wait_for_graph(
        editor, lambda state: is_range(state["selection"], length * 0.55, length * 0.8, length / 100)
    )
    assert abs(state["cursorMs"] - state["selection"]["startMs"]) <= 1
    QTest.qWait(300)
    assert wait_for_js(editor.web, MENU) == 0


def test_with_shift_the_zoomed_view_goes_along(editor) -> None:
    length = wait_for_graph(editor, lambda _state: True)["durationMs"]
    shift_drag(editor, 0.25, 0.5)
    wait_for_graph(editor, lambda state: is_range(state["selection"], length / 4, length / 2, 10))
    run_js(editor.web, f"window.__snappyTest.setViewport(0, {length / 8}, {length * 5 / 8})")
    mouse = RightButton(editor, shift=True)
    mouse.press(0.5)
    for ratio in (0.6, 0.75, 0.9, 1.0):
        mouse.move(ratio)
    wait_for_js_condition(editor.web, VIEW, lambda view: is_range(view, length / 4, length * 3 / 4, length / 100))
    mouse.release(1.0)
    wait_for_graph(editor, lambda state: is_range(state["selection"], length / 2, length * 3 / 4, length / 100))
    assert is_range(wait_for_js(editor.web, VIEW), length / 4, length * 3 / 4, length / 100)
