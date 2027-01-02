"""Logs, recent events, crash data and failed jobs, for the support report (F-RUN-02, F-RUN-03).

Pure Python, no Anki imports. Everything comes from the package's loggers: what a module logs is also an event.
A crash of the whole process is written down by Anki itself, in the crash.log of its folder.
"""

from __future__ import annotations

import json
import logging
import os
import shlex
import sys
import threading
import time
import traceback
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from logging.handlers import QueueHandler, RotatingFileHandler
from pathlib import Path
from queue import SimpleQueue
from typing import Any

EVENTS = 100
DEBUG_EVENTS = 2000
MAX_BYTES = 1024 * 1024
REST_SECONDS = 0.02  # longer than what we do at a card switch
FLUSH_SECONDS = 2.0  # a disk that hangs keeps nobody longer, above all not Anki when it closes
FILE = "snappy_audio_editor"
LINE = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

Event = dict[str, Any]


class Diagnostics:
    """One session of Anki. ``package`` is the name of the package, which its loggers start with."""

    def __init__(self, folder: Path, package: str) -> None:
        self.folder = folder
        self.texts = False  # of notes may be logged, too (editor_log.py)
        self.log_path = folder / f"{FILE}.log"
        self.session = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
        self.recent: deque[Event] = deque(maxlen=EVENTS)
        self.latest_error: Event | None = None
        self.failures: dict[str, Event] = {}  # the last one of each kind of job
        self.on_error: Callable[[logging.LogRecord], object] | None = None  # on the thread that logs
        self.unfinished: Event | None = None  # the session before, if it did not end
        self._logger = logging.getLogger(package)
        self._session_path = folder / f"{FILE}_session.json"
        self._log = _File(self.log_path, 3)
        self._log.setFormatter(logging.Formatter(LINE))
        self._events = _File(folder / f"{FILE}_events.jsonl", 1)
        self._events.setFormatter(_JsonFormatter(self))
        self._files: tuple[logging.Handler, ...] = ()  # besides the log; only the writer changes it
        self._recorder = _Recorder(self)
        self._queue: SimpleQueue[Any] = SimpleQueue()
        self._lines = _Lines(self._queue)
        self._others = _Others(self._logger)
        self._writer = threading.Thread(target=self._write, name="snappy-log", daemon=True)

    def start(self, *, debug: bool, before: Callable[[], list[logging.LogRecord]] = list) -> None:
        """``before`` gives what was said until now. Everyone else has heard it already."""
        self.unfinished = self._read_unfinished()
        self._write_session(ended=False)
        self._writer.start()
        for handler in (self._lines, self._recorder, self._others):
            self._logger.addHandler(handler)
        self._logger.propagate = False  # `_others` passes on what is for all
        for record in before():
            self._lines.handle(record)
            self._recorder.handle(record)
        self.set_debug(debug)
        self._watch_uncaught()
        if self.unfinished is not None:
            self._logger.warning("the session before did not end: %s", self.unfinished)

    def set_debug(self, debug: bool) -> None:
        """With debug logging, details are logged too, more events are kept, and they also go into a file."""
        self._logger.setLevel(logging.DEBUG if debug else logging.INFO)
        self.recent = deque(self.recent, maxlen=DEBUG_EVENTS if debug else EVENTS)
        self._queue.put(lambda: self._write_events(debug))  # in its turn: what was said before goes by the old setting

    def flush(self) -> None:
        """Wait until all that was said is in the files."""
        done = threading.Event()
        self._queue.put(done.set)
        if self._writer.is_alive():
            done.wait(FLUSH_SECONDS)

    def job_failed(self, method: str, params: dict[str, Any], error: dict[str, Any], commands: list[list[str]]) -> None:
        """The engine could not do a job; ``commands`` do by hand what it tried."""
        kind, job = _kind(method, params)
        failure = {
            "time": _now(),
            "job": job,
            "file": params.get("source") or params.get("path") or "",
            "message": f"{error.get('code', '')}: {error.get('message', '')}",
            "commands": [shlex.join(command) for command in commands],
        }
        self.failures[kind] = failure
        self._logger.warning("%s failed: %s", job, json.dumps(failure, ensure_ascii=False))

    def finish(self) -> None:
        """Anki ends as it should."""
        self._write_session(ended=True)
        self.flush()

    def release_files(self) -> None:
        """Close the files, so that Windows can delete them; the next line opens them again."""
        self.flush()
        self._log.close()
        self._events.close()

    def stop(self) -> None:
        self._logger.propagate = True
        for handler in (self._lines, self._recorder, self._others):
            self._logger.removeHandler(handler)
            handler.close()
        self._queue.put(None)
        if self._writer.is_alive():
            self._writer.join(FLUSH_SECONDS)
        for file in (self._log, self._events):
            file.close()

    def _write(self) -> None:
        """The writer's thread. The disk can take 100 ms for a line, and whoever logs, often Anki's main thread, must
        not wait for it (P7). Nor for this thread, which needs the same interpreter: after a pause it rests first, and
        then writes all that has been said meanwhile (P1)."""
        rested = False
        while (item := self._queue.get()) is not None:
            if isinstance(item, logging.LogRecord):
                if not rested:
                    time.sleep(REST_SECONDS)
                for file in (self._log, *self._files):
                    file.handle(item)
            else:
                work: Callable[[], object] = item
                work()
            rested = not self._queue.empty()

    def _write_events(self, wanted: bool) -> None:
        self._files = (self._events,) if wanted else ()
        if not wanted:
            self._events.close()

    def _read_unfinished(self) -> Event | None:
        try:
            found = json.loads(self._session_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return found if isinstance(found, dict) and found.get("ended") is False else None

    def _write_session(self, *, ended: bool) -> None:
        session = {"session": self.session, "process": os.getpid(), "time": _now(), "ended": ended}
        try:
            self._session_path.write_text(json.dumps(session), encoding="utf-8")
        except OSError as error:
            self._logger.warning("the session is not noted: %s", error)

    def _watch_uncaught(self) -> None:
        """Log the uncaught errors with a line of ours in them; whoever listened before still hears of every one."""
        main, thread = sys.excepthook, threading.excepthook

        def on_main(kind: type[BaseException], error: BaseException, trace: Any) -> None:
            self._uncaught(error)
            main(kind, error, trace)

        def on_thread(args: threading.ExceptHookArgs) -> None:
            if args.exc_value is not None:
                self._uncaught(args.exc_value)
            thread(args)

        sys.excepthook, threading.excepthook = on_main, on_thread

    def _uncaught(self, error: BaseException) -> None:
        folder = str(self.folder)
        if any(frame.filename.startswith(folder) for frame in traceback.extract_tb(error.__traceback__)):
            self._logger.error("uncaught", exc_info=error)


class _File(RotatingFileHandler):
    """A log that is made at its first line. A folder that can't be written is no reason to bother the user."""

    def __init__(self, path: Path, older: int) -> None:
        super().__init__(path, maxBytes=MAX_BYTES, backupCount=older, encoding="utf-8", delay=True)

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        pass


class _Lines(QueueHandler):
    """Hands the lines to the writer. Python's own copies each and has it in words twice, which a card switch feels."""

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        if record.exc_info or record.exc_text or record.stack_info:
            prepared: logging.LogRecord = super().prepare(record)
            return prepared
        record.msg, record.args = record.getMessage(), None  # as it is now; whoever comes next has less to do
        return record


class _Others(logging.Handler):
    """Passes warnings and errors on to the loggers above ours. Anki writes what gets there to its own output, on the
    thread that logs, so a line for each click would make it wait for the disk after all (P7)."""

    def __init__(self, logger: logging.Logger) -> None:
        super().__init__(logging.WARNING)
        self._logger = logger

    def emit(self, record: logging.LogRecord) -> None:
        if self._logger.parent is not None:
            self._logger.parent.callHandlers(record)


class _Recorder(logging.Handler):
    def __init__(self, diagnostics: Diagnostics) -> None:
        super().__init__()
        self._diagnostics = diagnostics

    def emit(self, record: logging.LogRecord) -> None:
        event = _event(record)
        self._diagnostics.recent.append(event)
        if record.levelno >= logging.ERROR:
            self._diagnostics.latest_error = event
            if self._diagnostics.on_error is not None:
                self._diagnostics.on_error(record)


class _JsonFormatter(logging.Formatter):
    def __init__(self, diagnostics: Diagnostics) -> None:
        super().__init__()
        self._session = diagnostics.session

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({"session": self._session, **_event(record)}, ensure_ascii=False)


_TEXT = logging.Formatter()


def _event(record: logging.LogRecord) -> Event:
    return {
        "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
        "level": record.levelname,
        "source": record.name.partition(".")[2],
        "event": _TEXT.format(record),
    }


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _kind(method: str, params: dict[str, Any]) -> tuple[str, str]:
    """Under which heading the report shows a failed job, and what the job was."""
    steps = params.get("steps") or [{}]
    operation = steps[0].get("op")
    if operation == "denoise":
        algorithm = str(steps[0].get("algorithm"))
        return "voice_only" if algorithm == "voice_only" else "denoise", f"denoise ({algorithm})"
    if operation == "dereverb":
        return "other", f"dereverb ({steps[0].get('method')})"
    if operation == "declick":
        return "other", f"declick ({steps[0].get('algorithm')})"
    if operation == "shorten_pauses":
        return "pauses", f"shorten_pauses ({steps[0].get('detector')})"
    return "other", str(operation or method)
