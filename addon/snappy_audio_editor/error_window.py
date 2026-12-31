"""The window after an unexpected error of ours (SPEC C75): the whole report, and two ways to pass it on."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from aqt import mw
from aqt.qt import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    Qt,
    QTimer,
    QVBoxLayout,
    qconnect,
)
from aqt.utils import openLink, supportText

from . import runtime
from .error_reports import KEY, ErrorReports, error_window, report
from .l10n import tr

SOON_MS = 500  # what goes wrong together is told together
LATER_MS = 5000  # another window waits for the user's answer, or no profile is open
EVENTS = 15
REPORTS = ErrorReports()
_window: QDialog | None = None
_waits = False


def heard(record: logging.LogRecord) -> None:
    """On the main thread."""
    REPORTS.hear(record)
    _look()


def _look() -> None:
    global _waits
    seconds = REPORTS.wait(error_window(runtime.config().get(KEY)))
    if seconds is None or _waits:
        return
    _waits = True
    QTimer.singleShot(max(SOON_MS, round(seconds * 1000)), _open_by_itself)


def _open_by_itself() -> None:
    global _waits
    _waits = False
    if mw is None:
        return
    if mw.col is None or QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
        _waits = True
        QTimer.singleShot(LATER_MS, _open_by_itself)
        return
    seconds = REPORTS.wait(error_window(runtime.config().get(KEY)))
    if seconds == 0:
        _open(mw, by_itself=True)
    elif seconds is not None:
        _look()


def show(parent: Any) -> bool:
    """By the button under Diagnostics; False when there was no error."""
    if _window is not None:
        _window.raise_()
        _window.activateWindow()
        return True
    if not REPORTS.errors:
        return False
    _open(parent, by_itself=False)
    return True


def _about() -> list[str]:
    commit = runtime.release_info().get("commit_hash", "")[:10]
    version = f"Snappy Audio Editor {runtime.VERSION}{f' ({commit})' if commit else ''}, {runtime.target()}"
    return [version, " | ".join(supportText().splitlines()[:3])]


def _open(parent: Any, *, by_itself: bool) -> None:
    global _window
    assert mw is not None
    events = [f"{each['time'][11:19]} {each['event']}" for each in list(runtime.diagnostics().recent)[-EVENTS:]]
    text, url = report(REPORTS, _about(), events, Path.home(), mw.pm.name or "")
    REPORTS.opened(by_itself=by_itself)
    window = _window = QDialog(parent)
    window.setWindowTitle(tr("Snappy Audio Editor: something went wrong"))
    window.resize(640, 460)
    layout = QVBoxLayout(window)
    why = tr("The add-on hit an error it did not expect. A report helps to repair it.")
    what = tr("This is all that a report contains. It may name audio files.")
    how = tr(
        "Nothing is sent by itself. “Report on GitHub” opens GitHub with this text; there you decide about posting it."
    )
    told = QLabel(f"{why}\n\n{what} {how}")
    told.setWordWrap(True)
    layout.addWidget(told)
    shown = QPlainTextEdit(text)
    shown.setReadOnly(True)
    shown.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    layout.addWidget(shown)
    where = QLabel(tr("When this window opens: Settings → Diagnostics & About."))
    where.setWordWrap(True)
    layout.addWidget(where)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    github = buttons.addButton(tr("Report on GitHub"), QDialogButtonBox.ButtonRole.ActionRole)
    copy = buttons.addButton(tr("Copy"), QDialogButtonBox.ButtonRole.ActionRole)
    close = buttons.button(QDialogButtonBox.StandardButton.Close)
    assert github is not None and copy is not None and close is not None
    for button in (github, copy):
        button.setAutoDefault(False)
    close.setDefault(True)  # Enter opens no browser

    def copied() -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            copy.setText(tr("Copied"))

    qconnect(github.clicked, lambda: openLink(url))
    qconnect(copy.clicked, copied)
    qconnect(buttons.rejected, window.reject)
    layout.addWidget(buttons)

    def finished(_result: int) -> None:
        global _window
        _window = None
        REPORTS.closed()
        window.deleteLater()
        _look()  # of what came meanwhile

    qconnect(window.finished, finished)
    if by_itself:  # the user may be typing: the keys stay where they are
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.show()
