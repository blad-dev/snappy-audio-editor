"""The window after an unexpected error (SPEC C75)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QPlainTextEdit, QPushButton

from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.dialog_helpers import open_settings_dialog
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure

pytestmark = pytest.mark.allow_error_log(r"on purpose")


@pytest.fixture
def errors(monkeypatch) -> Iterator[Any]:
    module = import_runtime_addon_module(".error_window")
    monkeypatch.setattr(module, "REPORTS", import_runtime_addon_module(".error_reports").ErrorReports())
    monkeypatch.setattr(module, "_waits", False)
    monkeypatch.setattr(module, "SOON_MS", 50)
    monkeypatch.setattr(module, "LATER_MS", 50)
    yield module
    if module._window is not None:
        module._window.close()


def _fail(name: str, *, thread: bool = False) -> None:
    logger = logging.getLogger(import_runtime_addon_module(".runtime").__name__)

    def fail() -> None:
        try:
            raise ValueError("on purpose")
        except ValueError:
            logger.exception("%s failed, on purpose", name)

    if thread:
        worker = threading.Thread(target=fail)
        worker.start()
        worker.join()
    else:
        fail()


def _button(window: QDialog, text: str) -> QPushButton:
    return next(each for each in window.findChildren(QPushButton) if each.text() == text)


@pytest.mark.parametrize("thread", [False, True], ids=["main thread", "worker"])
def test_an_error_opens_the_window_which_sends_nothing_by_itself(anki_mw, errors, monkeypatch, thread: bool) -> None:
    configure(anki_mw, error_window="few")
    opened: list[str] = []
    monkeypatch.setattr(errors, "openLink", opened.append)
    typing = QApplication.focusWidget()
    _fail("a command", thread=thread)
    wait_for_condition(lambda: errors._window is not None, timeout=5.0, message="no window")
    window = errors._window
    [text] = [each.toPlainText() for each in window.findChildren(QPlainTextEdit)]
    assert "ValueError: on purpose" in text
    assert "Snappy Audio Editor" in text
    assert QApplication.focusWidget() is typing
    assert opened == []
    _button(window, "Copy").click()
    assert QApplication.clipboard().text() == text
    _button(window, "Report on GitHub").click()
    [url] = opened
    assert url.startswith("https://github.com/blad-dev/snappy-audio-editor/issues/new?template=problem.yml")
    _fail("another command")
    QTest.qWait(300)
    assert errors._window is window
    window.close()
    QTest.qWait(300)
    assert errors._window is None, "not within the same minute"


def test_never_opens_none_and_the_button_shows_them_all_the_same(anki_mw, errors) -> None:
    configure(anki_mw, error_window="never")
    dialog = open_settings_dialog(anki_mw)
    try:
        click_selector(dialog, "[data-testid=settings-tab-diagnostics]", timeout=5.0)
        click_selector(dialog, "[data-testid=show-errors]", timeout=5.0)
        said = "document.querySelector('[data-testid=diagnostics-message]').textContent"
        wait_for_js_condition(dialog, said, lambda text: text == "No error since Anki was started.")
        _fail("a command")
        QTest.qWait(300)
        assert errors._window is None
        click_selector(dialog, "[data-testid=show-errors]", timeout=5.0)
        wait_for_condition(lambda: errors._window is not None, timeout=5.0, message="no window")
    finally:
        dialog.close()


def test_a_hundred_errors_a_second_open_one_window(anki_mw, errors) -> None:
    configure(anki_mw, error_window="every")
    import_runtime_addon_module(".runtime").diagnostics()  # before the log begins only the first 100 are kept
    for number in range(300):
        _fail(f"command {number}")
    wait_for_condition(lambda: errors._window is not None, timeout=5.0, message="no window")
    QTest.qWait(300)
    windows = [each for each in QApplication.topLevelWidgets() if "went wrong" in each.windowTitle()]
    assert len([each for each in windows if each.isVisible()]) == 1
    [error] = errors.REPORTS.errors.values()
    assert error.count == 300
