"""Logs, events, crash data and the support report (F-RUN-02, F-RUN-03); pure."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest
from snappy_audio_editor.diagnostics import DEBUG_EVENTS, EVENTS, Diagnostics
from snappy_audio_editor.support_report import LOG_TAIL_LINES, report_text, tail, without_user_name, write_report

NAME = "snappy_test_addon"
DENOISE = {
    "source": "/media/word.mp3",
    "steps": [{"op": "denoise", "algorithm": "rnnoise", "post_filter": False, "limit_db": 12}],
}
ERROR = {"code": "AQE-AUDIO-001", "message": "Invalid data found when processing input"}


@pytest.fixture
def made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Diagnostics]]:
    monkeypatch.setattr(sys, "excepthook", lambda *_: None)
    monkeypatch.setattr(threading, "excepthook", lambda *_: None)
    all_made: list[Diagnostics] = []
    yield all_made
    for each in all_made:
        each.stop()


def start(made: list[Diagnostics], folder: Path, *, debug: bool = False) -> Diagnostics:
    diagnostics = Diagnostics(folder, NAME)
    made.append(diagnostics)
    diagnostics.start(debug=debug)
    return diagnostics


def written(diagnostics: Diagnostics) -> str:
    diagnostics.flush()
    return diagnostics.log_path.read_text(encoding="utf-8")


def events_file(folder: Path) -> list[dict[str, object]]:
    path = folder / "snappy_audio_editor_events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_the_log_gets_what_every_module_says(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    logging.getLogger(f"{NAME}.editor").info("opened %s", "naïve.mp3")
    logging.getLogger(f"{NAME}.editor").debug("a detail")
    text = written(diagnostics)
    assert "editor - INFO - opened naïve.mp3" in text
    assert "a detail" not in text


class Stuck(logging.Handler):
    """A disk that takes nothing until ``free``."""

    def __init__(self) -> None:
        super().__init__()
        self.free, self.reached, self.lines = threading.Event(), threading.Event(), []

    def emit(self, record: logging.LogRecord) -> None:
        self.reached.set()
        self.free.wait(20)
        self.lines.append(record.getMessage())


def test_what_went_wrong_before_the_start_is_in_the_log_and_reported_once(tmp_path: Path) -> None:
    logger, heard, told = logging.getLogger("a_package.early"), [], []
    early = logging.LogRecord("a_package.early", logging.ERROR, "x.py", 1, "too early", None, None)
    ours = Diagnostics(tmp_path, "a_package")
    ours.on_error = heard.append
    logging.getLogger().addHandler(others := _Told(told))
    try:
        ours.start(debug=False, before=lambda: [early])
        logger.error("in time")
        ours.flush()
    finally:
        ours.stop()
        logging.getLogger().removeHandler(others)
    assert [record.getMessage() for record in heard] == ["too early", "in time"]
    text = ours.log_path.read_text("utf-8")
    assert (text.count("too early"), text.count("in time")) == (1, 1)
    assert told == ["in time"], "who listens to all loggers has heard the first one before"


class _Told(logging.Handler):
    def __init__(self, told: list[str]) -> None:
        super().__init__()
        self._told = told

    def emit(self, record: logging.LogRecord) -> None:
        self._told.append(record.getMessage())


def test_a_slow_disk_holds_nobody_who_logs(
    made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    diagnostics = start(made, tmp_path, debug=True)
    diagnostics.flush()
    stuck = Stuck()
    monkeypatch.setattr(diagnostics, "_log", stuck)
    log = logging.getLogger(f"{NAME}.editor")
    begun = time.monotonic()
    words = ["as", "said"]
    log.debug("first %s", words)
    words.clear()  # what is written is what was said, not what became of it
    assert stuck.reached.wait(5)
    other = threading.Thread(target=lambda: log.debug("from another thread"))
    other.start()
    other.join(5)
    log.debug("last")
    diagnostics.set_debug(False)
    diagnostics.set_debug(True)
    assert time.monotonic() - begun < 2
    assert stuck.lines == []
    stuck.free.set()
    diagnostics.flush()
    assert stuck.lines == ["first ['as', 'said']", "from another thread", "last"]


def test_a_disk_that_hangs_does_not_keep_anki_from_closing(
    made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    diagnostics = start(made, tmp_path)
    diagnostics.flush()
    stuck = Stuck()
    monkeypatch.setattr(diagnostics, "_log", stuck)
    logging.getLogger(NAME).info("never written")
    assert stuck.reached.wait(5)
    begun = time.monotonic()
    diagnostics.finish()
    diagnostics.stop()
    assert time.monotonic() - begun < 8
    stuck.free.set()


def test_a_disk_that_hangs_does_not_keep_the_process_alive(made: list[Diagnostics], tmp_path: Path) -> None:
    start(made, tmp_path)
    writers = [thread for thread in threading.enumerate() if thread.name == "snappy-log"]
    assert [thread.daemon for thread in writers] == [True]


def test_details_stay_in_our_files_and_warnings_reach_everyone(made: list[Diagnostics], tmp_path: Path) -> None:
    """Anki writes what reaches the root logger to its own output, on the thread that logs: again a slow disk (P7)."""

    class Others(logging.Handler):
        def __init__(self) -> None:
            super().__init__()
            self.heard: list[tuple[str, str]] = []

        def emit(self, record: logging.LogRecord) -> None:
            self.heard.append((record.levelname, record.getMessage()))

    others, log = Others(), logging.getLogger(f"{NAME}.editor")
    logging.getLogger().addHandler(others)
    try:
        diagnostics = start(made, tmp_path, debug=True)
        log.debug("a click")
        log.info("a version")
        log.warning("careful: %s", "disk")
        log.error("broken")
        assert others.heard == [("WARNING", "careful: disk"), ("ERROR", "broken")]
        assert all(said in written(diagnostics) for said in ("a click", "a version", "careful: disk", "broken"))
        diagnostics.stop()
        others.heard.clear()
        logging.getLogger(NAME).warning("after the end")
        assert others.heard == [("WARNING", "after the end")]
    finally:
        logging.getLogger().removeHandler(others)


def test_what_was_said_last_is_in_the_file_when_anki_closes(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    for number in range(300):
        logging.getLogger(NAME).info("line %s", number)
    diagnostics.finish()
    said = re.findall(r"line (\d+)", diagnostics.log_path.read_text(encoding="utf-8"))
    assert said == [str(number) for number in range(300)]


def test_a_stopped_log_leaves_no_thread_and_can_be_flushed(made: list[Diagnostics], tmp_path: Path) -> None:
    before = set(threading.enumerate())
    diagnostics = start(made, tmp_path)
    logging.getLogger(NAME).info("last words")
    diagnostics.stop()
    assert set(threading.enumerate()) <= before
    begun = time.monotonic()
    diagnostics.flush()
    diagnostics.release_files()
    assert time.monotonic() - begun < 1
    assert "last words" in diagnostics.log_path.read_text(encoding="utf-8")


def test_debug_logging_adds_details_and_the_events_file(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    log = logging.getLogger(f"{NAME}.editor")
    log.info("before")
    assert events_file(tmp_path) == []
    diagnostics.set_debug(True)
    log.debug("edit %s", 1)
    logging.getLogger(f"{NAME}.a.b").debug("naïve")
    diagnostics.set_debug(False)
    log.debug("edit 2")
    log.info("after")
    diagnostics.flush()
    assert diagnostics._events.stream is None  # closed: Windows deletes no open file
    assert [(event["level"], event["source"], event["event"]) for event in events_file(tmp_path)] == [
        ("DEBUG", "editor", "edit 1"),
        ("DEBUG", "a.b", "naïve"),
    ]
    assert "naïve" in (tmp_path / "snappy_audio_editor_events.jsonl").read_text(encoding="utf-8")
    assert events_file(tmp_path)[0]["session"] == diagnostics.session
    recent = [event["event"] for event in diagnostics.recent]
    assert recent[-4:] == ["before", "edit 1", "naïve", "after"]
    diagnostics.stop()
    log.info("after the end")
    assert diagnostics.recent[-1]["event"] == "after"


def test_only_the_last_events_are_kept_and_more_of_them_when_debugging(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    log = logging.getLogger(NAME)
    for number in range(EVENTS + 5):
        log.info("%s", number)
    assert len(diagnostics.recent) == EVENTS
    assert diagnostics.recent[-1]["event"] == str(EVENTS + 4)
    diagnostics.set_debug(True)
    for number in range(EVENTS + 5):
        log.info("%s", number)
    assert len(diagnostics.recent) == 2 * EVENTS + 5 <= DEBUG_EVENTS


def test_the_logs_are_kept_within_their_sizes(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path, debug=True)
    for _ in range(60):
        logging.getLogger(NAME).info("x" * 100_000)
    diagnostics.flush()
    sizes = {path.name: path.stat().st_size for path in tmp_path.iterdir()}
    assert sorted(name for name in sizes if "events" not in name and ".log" in name) == [
        f"snappy_audio_editor.log{end}" for end in ("", ".1", ".2", ".3")
    ]
    assert sorted(name for name in sizes if "events" in name) == [
        f"snappy_audio_editor_events.jsonl{end}" for end in ("", ".1")
    ]
    assert max(sizes.values()) <= 1024 * 1024


def test_a_session_that_did_not_end_is_noticed_by_the_next(made: list[Diagnostics], tmp_path: Path) -> None:
    first = start(made, tmp_path)
    assert first.unfinished is None
    second = start(made, tmp_path)
    assert second.unfinished is not None
    assert second.unfinished["session"] == first.session
    assert second.unfinished.keys() == {"session", "process", "time", "ended"}
    assert f"WARNING - the session before did not end: {second.unfinished}\n" in written(second)
    second.finish()
    assert start(made, tmp_path).unfinished is None


def test_a_broken_session_file_is_no_problem(made: list[Diagnostics], tmp_path: Path) -> None:
    (tmp_path / "snappy_audio_editor_session.json").write_text("[1", encoding="utf-8")
    assert start(made, tmp_path).unfinished is None


def test_a_folder_that_cannot_be_written_does_not_stop_the_add_on(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path / "gone")
    diagnostics.finish()
    assert str(diagnostics.recent[-1]["event"]).startswith("the session is not noted: [Errno 2] ")
    logging.getLogger(NAME).info("still kept")
    assert diagnostics.recent[-1]["event"] == "still kept"


def test_the_files_can_be_deleted_and_are_made_again(made: list[Diagnostics], tmp_path: Path) -> None:
    """Anki replaces the add-on's folder on an update; Windows deletes no open file."""
    diagnostics = start(made, tmp_path, debug=True)
    logging.getLogger(NAME).info("old")
    diagnostics.release_files()
    for path in tmp_path.iterdir():
        path.unlink()
    logging.getLogger(NAME).info("new")
    assert "new" in written(diagnostics)


def raised_in(folder: Path) -> BaseException:
    """An exception with a frame of a file in ``folder``."""
    try:
        exec(compile("raise ValueError('ours')", str(folder / "module.py"), "exec"), {})
    except ValueError as error:
        return error
    raise AssertionError


def test_uncaught_errors_of_ours_are_logged_and_everyones_go_on(
    made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    passed_on: list[object] = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: passed_on.append(args))
    monkeypatch.setattr(threading, "excepthook", lambda args: passed_on.append(args.exc_type))
    diagnostics = start(made, tmp_path)

    theirs = KeyError("another add-on")
    sys.excepthook(KeyError, theirs, None)
    assert diagnostics.latest_error is None

    ours = raised_in(tmp_path)
    sys.excepthook(ValueError, ours, ours.__traceback__)
    assert diagnostics.latest_error is not None
    assert str(diagnostics.latest_error["event"]).startswith("uncaught\nTraceback ")
    assert "ValueError: ours" in str(diagnostics.latest_error["event"])
    diagnostics.latest_error = None

    def fail() -> None:
        raise raised_in(tmp_path)

    thread = threading.Thread(target=fail)
    thread.start()
    thread.join()
    assert diagnostics.latest_error is not None
    threading.excepthook(threading.ExceptHookArgs((ValueError, None, None, None)))
    assert passed_on == [(KeyError, theirs, None), (ValueError, ours, ours.__traceback__), ValueError, ValueError]
    assert "ValueError: ours" in written(diagnostics)


def test_failures_are_kept_by_what_failed(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    voice = {**DENOISE, "steps": [{**DENOISE["steps"][0], "algorithm": "voice_only"}]}  # type: ignore[index, dict-item]
    diagnostics.job_failed("render", DENOISE, ERROR, [["ffmpeg", "-i", "a word.mp3"]])
    diagnostics.job_failed("render", voice, ERROR, [])
    cut = {"op": "shorten_pauses", "detector": "silero_vad"}
    diagnostics.job_failed("render", {"source": "naïve.mp3", "steps": [cut]}, ERROR, [])
    diagnostics.job_failed("analyze", {"path": "/media/b.mp3"}, ERROR, [])
    assert sorted(diagnostics.failures) == ["denoise", "other", "pauses", "voice_only"]
    assert diagnostics.failures["denoise"]["file"] == "/media/word.mp3"
    assert diagnostics.failures["denoise"]["commands"] == ["ffmpeg -i 'a word.mp3'"]
    assert (diagnostics.failures["other"]["job"], diagnostics.failures["other"]["file"]) == ("analyze", "/media/b.mp3")
    assert diagnostics.failures["pauses"]["job"] == "shorten_pauses (silero_vad)"
    log = written(diagnostics)
    assert "Invalid data" in log and "WARNING - denoise (rnnoise) failed: {" in log and "naïve.mp3" in log
    diagnostics.job_failed("analyze", {}, {}, [])
    assert (diagnostics.failures["other"]["file"], diagnostics.failures["other"]["message"]) == ("", ": ")


def test_the_report_has_all_a_developer_needs(made: list[Diagnostics], tmp_path: Path) -> None:
    diagnostics = start(made, tmp_path)
    diagnostics.job_failed("render", DENOISE, ERROR, [["ffmpeg", "-y"], ["rnnoise"]])
    logging.getLogger(NAME).error("page error in settings: %s", "x is undefined")
    crash_log = tmp_path / "crash.log"
    crash_log.write_text("Fatal Python error: Segmentation fault\n", encoding="utf-8")
    text = report_text(
        diagnostics,
        about={"Add-on version": "1.0", "Release commit": ""},
        engine={"state": "ready", "checks": {"MP3": "ok"}},
        crash_log=crash_log,
    )
    assert text.startswith("Snappy Audio Editor Support Report\nGenerated: ")
    for part in (
        "Add-on version: 1.0",
        "Release commit: n/a",
        '"MP3": "ok"',
        "Latest denoise failure\n",
        "File: /media/word.mp3",
        "Message: AQE-AUDIO-001: Invalid data found when processing input",
        "1. ffmpeg -y\n2. rnnoise",
        "Latest Voice Only failure\nNone in this session.",
        "Latest pause-shortening failure\nNone in this session.",
        "Latest error\n",
        "x is undefined",
        "Previous session ended cleanly: yes",
        "Fatal Python error: Segmentation fault",
        "Recent events",
        f"Log (last {LOG_TAIL_LINES} lines)\n2",  # and then its first line, which begins with the year
    ):
        assert part in text, part
    latest = text.split("Latest error\n")[1].splitlines()[0]
    assert latest.endswith(": page error in settings: x is undefined")


def test_the_report_goes_into_a_file_of_its_own(tmp_path: Path) -> None:
    folder = tmp_path / "user_files"  # not there yet either
    first, second = write_report(folder, "one"), write_report(folder, "zwei ü")
    assert first != second
    assert first.parent == folder / "support_reports"
    assert re.fullmatch(r"support-report-\d{8}-\d{6}-[0-9a-f]{8}\.txt", first.name)
    assert second.read_text(encoding="utf-8") == "zwei ü"


def test_the_end_of_a_file(tmp_path: Path) -> None:
    path = tmp_path / "a.log"
    assert tail(path, 2) == f"File not found: {path}"
    path.write_text("", encoding="utf-8")
    assert tail(path, 2) == "(empty)"
    path.write_bytes(b"1\n2\n\xff3\n")
    assert tail(path, 2) == "2\n\ufffd3"


REPORT = """\
Snappy Audio Editor Support Report
Generated: (now)
Add-on version: 1.0

Audio engine
{
  "state": "naïve"
}

Latest denoise failure
Time: (now)
Job: denoise (rnnoise)
File: /media/word.mp3
Message: AQE-AUDIO-001: Invalid data found when processing input
The same by hand:
(it failed before the first command)

Latest Voice Only failure
None in this session.

Latest pause-shortening failure
None in this session.

Latest failure of another audio job
None in this session.

Latest error
None in this session.

Recent events
(now) INFO : 2
(now) INFO : 3

Crash data
This session: (session)
Previous session ended cleanly: no, {"session": "before", "ended": false}
Anki's crash log ((folder)/crash.log):
File not found: (folder)/crash.log

Log (last 200 lines)
File not found: (folder)/snappy_audio_editor.log
"""


def test_the_whole_report(made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The temporary folder may lie in the home folder, which a report does not name.
    monkeypatch.setattr("snappy_audio_editor.support_report.Path.home", lambda: tmp_path / "maria")
    monkeypatch.setattr("snappy_audio_editor.support_report.EVENT_COUNT", 2)
    before = '{"session": "before", "ended": false}'
    (tmp_path / "snappy_audio_editor_session.json").write_text(before, encoding="utf-8")
    diagnostics = start(made, tmp_path)
    diagnostics.job_failed("render", DENOISE, ERROR, [])
    for number in range(4):
        logging.getLogger(NAME).info("%s", number)
    diagnostics.release_files()
    diagnostics.log_path.unlink()
    about, crash_log = {"Add-on version": "1.0"}, tmp_path / "crash.log"
    text = report_text(diagnostics, about=about, engine={"state": "naïve"}, crash_log=crash_log)
    text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{3})?\+00:00", "(now)", text)
    text = text.replace(f"{tmp_path}{os.sep}", "(folder)/")
    assert text.replace(diagnostics.session, "(session)") == REPORT


@pytest.mark.skipif(sys.platform == "win32", reason="time zones can't be set there")
def test_every_time_is_utc_wherever_the_user_lives(
    made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform != "win32"  # for the type checker
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    try:
        diagnostics = start(made, tmp_path)
        diagnostics.job_failed("render", DENOISE, ERROR, [])
        report = write_report(tmp_path, "").name
    finally:
        monkeypatch.undo()
        time.tzset()
    assert re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", diagnostics.session)
    times = [datetime.strptime(diagnostics.session[:15], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)]
    times.append(datetime.strptime(report[15:30], "%Y%m%d-%H%M%S").replace(tzinfo=UTC))
    for text in (diagnostics.recent[-1]["time"], diagnostics.failures["denoise"]["time"]):
        times.append(datetime.fromisoformat(str(text)))
        assert str(text).endswith("+00:00")
    assert all(abs(each - datetime.now(UTC)) < timedelta(minutes=1) for each in times)


@pytest.mark.parametrize(
    ("home", "text", "said"),
    [
        (PurePosixPath("/home/maria"), "/home/maria/.local/a.log", "~/.local/a.log"),
        (PurePosixPath("/home/maria"), '"/home/maria"', '"~"'),
        (PurePosixPath("/home/maria"), "/media/maria/usb/x.mp3", "/media/<user>/usb/x.mp3"),
        (PurePosixPath("/home/maria"), "/home/mariana/x", "/home/mariana/x"),
        (PurePosixPath("/home/maria"), "maria.mp3 of Maria", "maria.mp3 of Maria"),
        (PurePosixPath("/Users/anna.b"), "file:///Users/anna.b/Library", "file://~/Library"),
        (PureWindowsPath("C:\\Users\\Max M"), "C:\\Users\\Max M\\AppData", "~\\AppData"),
        (PureWindowsPath("C:\\Users\\Max M"), '"c:\\\\users\\\\max m\\\\AppData"', '"~\\\\AppData"'),
        (PureWindowsPath("C:\\Users\\Max M"), "C:/Users/Max M/x and D:\\Max M\\y", "~/x and D:\\<user>\\y"),
        (PurePosixPath("/"), "/var/log/a", "/var/log/a"),
        (PurePosixPath("/root"), "/root/a", "~/a"),
        (PurePosixPath("/home/Xaver"), "/home/Xaver/a", "~/a"),
        (PurePosixPath("/home/X"), "/home/X/a", "~/a"),
        (PurePosixPath("/home/maria"), "/media/MARIA/usb", "/media/<user>/usb"),
    ],
)
def test_a_report_does_not_name_the_user(home: PurePath, text: str, said: str) -> None:
    """SPEC C37: people post these reports."""
    assert without_user_name(text, home) == said


def test_the_whole_report_is_without_the_users_name(tmp_path, monkeypatch) -> None:
    home = tmp_path / "home" / "maria"
    monkeypatch.setattr("snappy_audio_editor.support_report.Path.home", lambda: home)
    diagnostics = Diagnostics(home / "logs", "snappy_audio_editor")
    about = {"Add-on folder": str(home / "addons21"), "Media": str(home / "Muster" / "media")}
    engine = {"path": str(home / "engine")}
    text = report_text(diagnostics, about=about, engine=engine, crash_log=home / "crash.log", profile="Muster")
    assert "maria" not in text
    assert f"Media: ~{os.sep}<profile>{os.sep}media" in text
    assert f"Add-on folder: ~{os.sep}addons21" in text


def test_a_name_with_spaces_and_a_profile_in_other_letters_are_hidden() -> None:
    text = r"C:\Users\JOANNM~1\Temp D:\Anki2\MUSTER\collection.media"
    said = without_user_name(text, PureWindowsPath(r"C:\Users\Jo Ann.Muster"), "Muster")
    assert said == r"C:\Users\<user>\Temp D:\Anki2\<profile>\collection.media"


def test_the_short_form_of_the_users_name_and_the_profile_are_hidden_too() -> None:
    text = (
        r"C:\Users\JOHANN~1\AppData\Local\Temp\x.wav"
        r" C:\\Users\\Johanna\\AppData\\Anki2\\Johanna Muster\\collection.media"
        r" C:\Users\Johanna\Anki2\addons21\a.py"
    )
    said = without_user_name(text, PureWindowsPath(r"C:\Users\Johanna"), "Johanna Muster")
    assert said == (
        r"C:\Users\<user>\AppData\Local\Temp\x.wav ~\\AppData\\Anki2\\<profile>\\collection.media ~\Anki2\addons21\a.py"
    )


def test_a_line_is_written_after_the_moment_it_is_said_in(
    made: list[Diagnostics], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The writer would take the interpreter from Anki's main thread in the middle of a card switch (P1)."""
    diagnostics = start(made, tmp_path, debug=True)
    diagnostics.flush()
    monkeypatch.setattr("snappy_audio_editor.diagnostics.REST_SECONDS", 0.5)
    log = logging.getLogger(f"{NAME}.editor")
    for number in range(20):
        log.debug("line %s", number)
    time.sleep(0.1)
    assert not diagnostics.log_path.exists()
    begun = time.monotonic()
    lines = written(diagnostics).splitlines()
    assert time.monotonic() - begun < 1.5  # it rests once, not before each line
    assert [line.rpartition(" - ")[2] for line in lines] == [f"line {number}" for number in range(20)]
