"""Add, pressed while a sound is still being made, waits for it (SPEC C65): Anki would add the note with the old one."""

from __future__ import annotations

import logging
import weakref
from collections.abc import Callable
from typing import Any

from .editor_session import EditorSession, later, session_of

LOOK_MS = 30
logger = logging.getLogger(__name__)


def _making(editor: Any) -> EditorSession | None:
    session = session_of(editor)
    if session is None:
        return None
    files = (fs for each in session.fields.values() for fs in each)
    return session if session.restoring or any(fs.busy for fs in files) else None


def once_made(editor: Any, add: Callable[[], object], leave: Callable[[], object] = lambda: None) -> None:
    """``add`` once no edit runs in ``editor`` any more: at once, mostly. ``leave`` instead when the edit fails or is
    stopped, or the note goes away: the user has read why, and presses Add again to have the old sound."""
    session = _making(editor)
    if session is None:
        add()
        return
    if session.adding:
        return  # pressed again
    session.adding, session.failed = True, False
    editor_ref = weakref.ref(editor)

    def look() -> None:
        editor = editor_ref()
        if session_of(editor) is session and _making(editor) is not None:
            later(LOOK_MS, look)
            return
        session.adding = False
        (leave if session.failed or session_of(editor) is not session else add)()

    later(LOOK_MS, look)


def on_window(window: Any) -> None:
    """Anki's classic Add window: its button, which its shortcuts press, too. The new one has its button on the page."""
    from aqt.qt import qconnect

    button = getattr(window, "addButton", None)
    if button is None:
        return
    try:
        button.clicked.disconnect(window.add_current_note)
    except (AttributeError, TypeError):  # another add-on has its own way there
        logger.info("Add does not wait for edits in this window")
        return
    window_ref = weakref.ref(window)

    def add() -> None:
        window = window_ref()
        if window is not None and window.editor.web is not None:
            window.add_current_note()

    def pressed(*_checked: object) -> None:
        window = window_ref()
        if window is None:
            return
        try:
            once_made(window.editor, add)
        except Exception:  # whatever goes wrong here, a note can be added
            logger.exception("Add could not wait")
            add()

    qconnect(button.clicked, pressed)
