"""Which unexpected errors the user is told of, and what the report says (SPEC C75)."""

from __future__ import annotations

import errno
import logging
import sys
import urllib.parse
from pathlib import Path, PurePosixPath

import pytest
from snappy_audio_editor.diagnostics import Diagnostics
from snappy_audio_editor.error_reports import KEPT, LONGEST_URL, ErrorReports, error_window, report

HOME = PurePosixPath("/home/maria")


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def reports(clock: Clock) -> ErrorReports:
    return ErrorReports(clock)


def record(message: str = "command %s failed", error: BaseException | None = None) -> logging.LogRecord:
    info = None if error is None else (type(error), error, error.__traceback__)
    args = ("denoise",) if "%s" in message else None
    return logging.LogRecord("a.editor", logging.ERROR, "x.py", 1, message, args, info)


def raised(error: BaseException, place: int = 1) -> BaseException:
    """``error`` as from line ``place`` of a file."""
    try:
        exec(compile("\n" * (place - 1) + "raise error", "/home/maria/anki/editor.py", "exec"), {"error": error})
    except BaseException as caught:
        return caught
    raise AssertionError


def test_the_same_error_is_told_once_and_counted(reports: ErrorReports) -> None:
    for name in ("one.mp3", "two.mp3"):
        reports.hear(record(error=raised(ValueError(name))))
    assert [each.count for each in reports.errors.values()] == [2]
    assert reports.wait("few") == 0
    reports.opened(by_itself=True)
    reports.closed()
    reports.hear(record(error=raised(ValueError("three.mp3"))))
    assert reports.wait("every") is None


def test_a_minute_lies_between_two_windows_and_three_are_enough(reports: ErrorReports, clock: Clock) -> None:
    for number in range(1, 5):
        reports.hear(record(error=raised(ValueError(), number)))
        if number == 4:
            assert reports.wait("few") is None
            assert reports.wait("every") == 60
            break
        assert reports.wait("few") == (0 if number == 1 else 60)
        clock.now += 60
        assert reports.wait("few") == 0
        reports.opened(by_itself=True)
        reports.hear(record(error=raised(KeyError(), number)))
        assert reports.wait("every") is None, "never two windows at once"
        for each in reports.errors.values():
            each.told = True
        reports.closed()


def test_a_window_the_user_opened_counts_for_nothing(reports: ErrorReports) -> None:
    reports.hear(record(error=raised(ValueError())))
    reports.opened(by_itself=False)
    reports.closed()
    assert reports.windows == 0
    reports.hear(record(error=raised(KeyError())))
    assert reports.wait("few") == 0


def test_never_means_never(reports: ErrorReports) -> None:
    reports.hear(record(error=raised(ValueError())))
    assert reports.wait("never") is None


@pytest.mark.parametrize(
    "heard",
    [record(error=raised(OSError(errno.ENOSPC, "No space left"))), record("uncaught", raised(ValueError()))],
    ids=["a full disk", "Anki shows its own window"],
)
def test_some_errors_open_no_window_but_are_listed(reports: ErrorReports, heard: logging.LogRecord) -> None:
    reports.hear(heard)
    assert reports.wait("every") is None
    assert len(reports.errors) == 1


def test_errors_without_end_need_no_memory_without_end(reports: ErrorReports) -> None:
    for number in range(1, KEPT + 1001):
        reports.hear(record(f"a page's error (Settings): number {'x' * (number % 2000)}"))
    assert (len(reports.errors), reports.others) == (KEPT, 1000)
    text, url = report(reports, ["1.0"], [], HOME)
    assert "1000 other errors" in text or len(url) <= LONGEST_URL


def test_a_report_has_no_user_name_and_is_all_that_is_sent(reports: ErrorReports) -> None:
    reports.hear(record(error=raised(ValueError("/home/maria/Anki/Maria S/collection.media/a.mp3"))))
    events = ["22:14:01 command: /home/maria/x"]
    text, url = report(reports, ["Snappy 1.0", "Anki 26.11"], events, HOME, "Maria S")
    assert "maria" not in text.lower()
    assert "maria" not in urllib.parse.unquote_plus(url).lower()
    assert "~/Anki/<profile>/collection.media/a.mp3" in text
    fields = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert fields["report"] == [f"```text\n{text}\n```"]
    assert fields["title"] == ["ValueError in editor.py:1"]
    assert fields["versions"] == ["Snappy 1.0; Anki 26.11"]
    form = (Path(__file__).parents[2] / ".github" / "ISSUE_TEMPLATE" / fields["template"][0]).read_text("utf-8")
    assert all(f"id: {name}\n" in form for name in ("versions", "report"))


@pytest.mark.parametrize("letters", ["x", "я", "日"])
def test_a_long_report_fits_into_an_address_and_keeps_the_error_itself(reports: ErrorReports, letters: str) -> None:
    for number in range(1, 30):
        reports.hear(record(error=raised(ValueError(f"{letters * 900} the end"), number)))
    text, url = report(reports, ["1.0"], [letters * 500] * 15, HOME)
    assert len(url) <= LONGEST_URL
    assert "ValueError" in text
    assert "the end" in text


def test_each_error_of_the_log_is_heard_once_and_a_warning_is_not(tmp_path: Path) -> None:
    heard: list[logging.LogRecord] = []
    made = Diagnostics(tmp_path, "a_package")
    made.on_error = heard.append
    made.start(debug=False)
    try:
        logger = logging.getLogger("a_package.editor")
        logger.warning("only this")
        logger.error("that")
        assert [each.getMessage() for each in heard] == ["that"]
    finally:
        made.stop()
        sys.excepthook = sys.__excepthook__


def test_an_unknown_choice_is_the_default() -> None:
    assert [error_window(value) for value in ("every", "never", "often", None, 3)] == ["every", "never", *["few"] * 3]
