"""What there is once in Anki: the engine client, the settings, the paths, the logs, and test-mode timing.

Nothing here knows the editor or a window. What they have to hear of goes to ``listeners``, which startup.py fills."""

from __future__ import annotations

import atexit
import functools
import json
import logging
import os
import platform
import shutil
import sys
import sysconfig
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

from aqt import mw

from . import _GC_MS, TEST_MODE, record_work
from .errors import AQE_RUNTIME_ASSET_MISSING
from .l10n import ENGLISH, language, tr_later

if TYPE_CHECKING:
    from .batch import Tools
    from .diagnostics import Diagnostics
    from .dialogue_model import DialogueModel
    from .engine_client import EngineClient
    from .engine_setup import EngineSetup
    from .persistent_undo import PersistentUndo

VERSION = "1.0.0b5"
ENGINE_VERSION = "0.4.0"  # and engine.lock.json's
DIAGNOSTICS_DELAY_MS = 200
ENGINE_START_DELAY_MS = 300
ENGINE_STATUS = {
    "ready": tr_later("Ready"),
    "missing": tr_later("Not installed"),
    "mismatch": tr_later("Made for another version of the add-on"),
    "failed": tr_later("Stopped repeatedly"),
    "stopped": tr_later("Stopped"),
}
ADDON_DIR = Path(__file__).resolve().parent
USER_FILES = ADDON_DIR / "user_files"  # what Anki keeps when the add-on is updated; the rest is gone then
PACKAGE = __name__.split(".")[0]

F = TypeVar("F", bound=Callable[..., Any])

_closed = False  # a profile was closed since Anki started
_client: EngineClient | None = None
_engine_setup: EngineSetup | None = None
_output_dir: Path | None = None
_persistent_undo: PersistentUndo | None = None
_diagnostics: Diagnostics | None = None
_dialogue: DialogueModel | None = None
_diagnostics_lock = threading.Lock()
logger = logging.getLogger(__name__)


class Listeners:
    """Who hears of what happens here. Each does nothing until startup.py has put in the modules that want to know."""

    def __init__(self) -> None:
        self.settings_saved: Callable[[dict[str, Any], dict[str, Any]], None] = lambda before, now: None
        self.engine_note: Callable[[str], None] = lambda note: None
        self.engine_state: Callable[[], None] = lambda: None  # without it: asking for it starts the engine
        self.error: Callable[[logging.LogRecord], None] = lambda record: None  # on the main thread
        self.closing: Callable[[bool], None] = lambda anki_asks: None


listeners = Listeners()


class _Early(logging.Handler):
    """Keeps what goes wrong before the log is there, which starts late so that Anki opens fast."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self._records: list[logging.LogRecord] = []
        logging.getLogger(PACKAGE).addHandler(self)

    def emit(self, record: logging.LogRecord) -> None:
        if len(self._records) < 100:
            self._records.append(record)

    def end(self) -> list[logging.LogRecord]:
        logging.getLogger(PACKAGE).removeHandler(self)
        return self._records


_early = _Early()


def main_thread_work(name: str) -> Callable[[F], F]:
    """Record how long a main-thread entry point runs, in test mode only."""

    def decorate(fn: F) -> F:
        if not TEST_MODE:
            return fn

        @functools.wraps(fn)
        def timed(*args: Any, **kwargs: Any) -> Any:
            started, gc_started, cpu_started = time.perf_counter(), _GC_MS[0], time.thread_time()
            try:
                return fn(*args, **kwargs)
            finally:
                record_work(name, started, gc_started, cpu_started)

        return timed  # type: ignore[return-value]

    return decorate


def target() -> str:
    # On Windows the kind of this process, not of the processor: an ARM computer runs Anki for x86-64, and our engine.
    machine = sysconfig.get_platform().removeprefix("win-") if sys.platform == "win32" else platform.machine().lower()
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    return f"{machine}-{sys.platform}"


def engine_path() -> Path:
    override = os.environ.get("SNAPPY_ENGINE_PATH")
    if override:
        return Path(override)
    name = "snappy-engine.exe" if sys.platform == "win32" else "snappy-engine"
    return USER_FILES / "engine" / f"{ENGINE_VERSION}-{target()}" / name


def engine_setup() -> EngineSetup:
    global _engine_setup
    if _engine_setup is None:
        from .engine_setup import EngineSetup

        _engine_setup = EngineSetup(
            engine_path(),
            ADDON_DIR / "engine.lock.json",
            target(),
            engine=client,
            on_note=lambda note: run_on_main(lambda: _on_engine_note(note)),
        )
    return _engine_setup


def engine_note() -> str:
    """Why the engine cannot work yet, for the user; "" when nothing is known against it."""
    return "" if _engine_setup is None else _engine_setup.note


@main_thread_work("engine_note")
def _on_engine_note(note: str) -> None:
    listeners.engine_note(note)
    listeners.engine_state()


def config() -> dict[str, Any]:
    assert mw is not None
    return with_new_buttons(mw.addonManager.getConfig(__name__) or {})


def with_new_buttons(saved: dict[str, Any]) -> dict[str, Any]:
    """A button that came after the user chose theirs is shown until they hide it (SPEC C69, C81). Whoever hid all of
    them wants no toolbar."""
    version, buttons = saved.get("_config_version"), saved.get("visible_editor_buttons")
    if not isinstance(version, int) or version >= 5:
        return saved
    new = {**saved, "_config_version": 5}
    if isinstance(buttons, list) and buttons:
        came = ((4, "aqe:declick"), (5, "aqe:dereverb"))
        later = [button for when, button in came if version < when and button not in buttons]
        new["visible_editor_buttons"] = [*buttons, *later]
    return new


def save_config(new: dict[str, Any]) -> None:
    """Store the settings; what is open goes on with them."""
    assert mw is not None
    before = config()
    mw.addonManager.writeConfig(__name__, new)
    diagnostics().set_debug(bool(new.get("debug_logging")))
    if _client is not None:
        background_workers()
    listeners.settings_saved(before, config())


def web_url(name: str) -> str:
    """The script ``name``, in the user's language: each has a build of its own."""
    assert mw is not None
    folder = "" if language() == ENGLISH else f"{language()}/"
    return f"/_addons/{mw.addonManager.addonFromModule(__name__)}/web/{folder}{name}"


def diagnostics() -> Diagnostics:
    """The logs and what else a support report needs (F-RUN-02)."""
    global _diagnostics
    with _diagnostics_lock:
        if _diagnostics is None:
            from .diagnostics import Diagnostics

            started = Diagnostics(ADDON_DIR, PACKAGE)
            started.on_error = _tell_of_error
            started.start(debug=bool(config().get("debug_logging")), before=_early.end)
            atexit.register(started.finish)
            _diagnostics = started
            logger.info(
                "version %s, engine %s, %s, %s",
                VERSION,
                ENGINE_VERSION,
                target(),
                release_info() or "no release_info.json",
            )
        return _diagnostics


@main_thread_work("diagnostics_start")
def start_diagnostics() -> None:
    """On a thread of its own: it reads and writes files, and a slow disk once took 49 ms (P7)."""
    threading.Thread(target=diagnostics, name="snappy-diagnostics", daemon=True).start()


def _tell_of_error(record: logging.LogRecord) -> None:
    """An error of ours, on any thread: the user may be told of it (SPEC C75)."""

    def tell() -> None:
        try:
            listeners.error(record)
        except Exception:  # an error about errors is not told of, or it would never end
            logger.warning("the user is not told of an error", exc_info=True)

    if mw is not None:
        mw.taskman.run_on_main(tell)


def log_path() -> Path:
    return diagnostics().log_path


def written_log() -> Path:
    """The log with all that was said until now; not on the main thread, for the disk may be slow."""
    diagnostics().flush()
    return log_path()


def release_info() -> dict[str, str]:
    """Which commit this copy was built from; a copy run from the source has no such file."""
    try:
        found = json.loads((ADDON_DIR / "release_info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(key): str(value) for key, value in found.items()} if isinstance(found, dict) else {}


def page_error(page: str, command: dict[str, Any]) -> None:
    logger.error("a page's error (%s): %s\n%s", page, command.get("text"), command.get("stack"))


def output_dir() -> Path:
    """Where the engine renders; Python then adds the files through Anki's media API."""
    global _output_dir
    if _output_dir is None or not _output_dir.is_dir():  # the system may clean up while Anki stays open for days
        _output_dir = Path(tempfile.mkdtemp(prefix="snappy-render-"))
    return _output_dir


def remove_output_dir() -> None:
    global _output_dir
    folder, _output_dir = _output_dir, None
    if folder is not None:
        shutil.rmtree(folder, ignore_errors=True)


def run_on_main(fn: Callable[[], None]) -> None:
    """On the main thread, and never before the caller there goes on: Anki's own runs it at once in that case, so that
    the answer to a request came before its number, and with the client's lock held."""
    assert mw is not None
    work = main_thread_work("engine-callback")(fn)
    if threading.current_thread() is threading.main_thread():
        from aqt.qt import QTimer

        QTimer.singleShot(0, work)
    else:
        mw.taskman.run_on_main(work)


def persistent_undo() -> PersistentUndo:
    """The persistent undo journal (F-HIS-02); its worker thread starts on first use."""
    global _persistent_undo
    if _persistent_undo is None:
        from .persistent_undo import DB_FILENAME, PersistentUndo

        def post(fn: Callable[[], None]) -> None:
            assert mw is not None
            mw.taskman.run_on_main(main_thread_work("persistent-undo-callback")(fn))

        _persistent_undo = PersistentUndo(USER_FILES / DB_FILENAME, post)
    return _persistent_undo


def on_note_added(note: Any) -> None:
    """Its edits in the Add window can be undone from now on, too (SPEC C70)."""
    if _persistent_undo is not None and mw is not None and mw.col is not None:  # else nothing was edited yet
        _persistent_undo.added(Path(mw.col.media.dir()), note.id, list(note.fields))


def artifact_root() -> Path:
    """Where Shorten Pauses keeps its runs (F-OPS-11)."""
    from .pause_artifacts import FOLDER

    return ADDON_DIR / FOLDER


def background_workers() -> int:
    """How many files Batch, Export and the engine's background lane work on at once, as Settings has it."""
    from .engine_client import workers_for  # not at Anki's start (P8)

    workers = workers_for(config(), os.cpu_count() or 1)
    if _client is not None:
        _client.set_background_workers(workers)
    return workers


def dialogue_model() -> DialogueModel:
    global _dialogue
    if _dialogue is None:
        from .dialogue_model import DialogueModel

        _dialogue = DialogueModel(USER_FILES / "models")
    return _dialogue


def engine_call(
    method: str,
    params: dict[str, Any],
    *,
    canceled: Callable[[], bool] = lambda: False,
    gives_up: Callable[[], bool] = lambda: False,
) -> dict[str, Any]:
    """The engine's reply, for worker threads. ``canceled`` stops the job. One with Dialogue waits for its model first,
    until it ``gives_up``."""
    from .dialogue_model import steps_with_it
    from .engine_install import InstallError, StoppedError

    engine = client()
    if steps_with_it(params):
        try:
            dialogue_model().ensure(canceled=lambda: canceled() or gives_up(), again=False)
        except (InstallError, StoppedError) as error:
            return {"error": {"code": AQE_RUNTIME_ASSET_MISSING, "message": str(error) or "stopped"}}
        params = dialogue_model().into(params)
    return engine.call(method, params, canceled=canceled)


def batch_tools(config: dict[str, Any], canceled: Callable[[], bool] = lambda: False) -> Tools:
    """What Batch and the triggers work with, for a thread of theirs."""
    from .batch import Tools
    from .jobs import add_file
    from .pause_artifacts import new_run

    assert mw is not None and mw.col is not None
    media, artifacts = mw.col.media, artifact_root()
    return Tools(
        config=config,
        media_dir=Path(media.dir()),
        output_dir=output_dir(),
        artifact_dir=lambda name: new_run(artifacts, name),
        call=functools.partial(engine_call, gives_up=canceled),
        add_media=lambda path: add_file(media, path),
    )


@main_thread_work("clean_up_artifacts")
def clean_up_artifacts() -> None:
    """Delete old Shorten Pauses runs, off the main thread; at most once a day (SPEC C3)."""
    from .pause_artifacts import start_clean_up

    start_clean_up(artifact_root())


def client() -> EngineClient:
    """The engine client, started now if Anki has not gone idle yet."""
    global _client
    if _client is None:
        from .engine_client import EngineClient  # not at Anki's start (P8)

        _client = EngineClient(
            [str(engine_path())],
            run_on_main=run_on_main,
            on_state=_on_engine_state,
            on_failure=lambda *failure: diagnostics().job_failed(*failure),
            background_workers=background_workers(),
        )
        _client.start()
    return _client


def engine_status() -> str:
    """How the engine is, in a few words."""
    return engine_note() or ENGINE_STATUS.get(client().state, tr_later("Starting"))()


def _on_engine_state(state: str) -> None:
    logger.info("the engine: %s", state)
    if _client is not None:
        listeners.engine_state()


@main_thread_work("engine_start")
def start_engine() -> None:
    if engine_path().is_file() or engine_setup().ensure():  # its modules are loaded only when they are needed
        client()


def release_files() -> None:
    """Before Anki replaces or deletes the add-on's folder: Windows deletes no file in use. What is needed again
    starts again."""
    shutdown()
    if _diagnostics is not None:
        _diagnostics.release_files()


def on_profile_did_open() -> None:
    """Another profile: a download that closing the last one ended goes on. The first profile's start does its own."""
    if _closed and mw is not None:
        mw.progress.single_shot(ENGINE_START_DELAY_MS, start_engine, False)


def _go_on_with_engine() -> None:
    """The user cancelled quitting: the download that it ended goes on."""
    if _engine_setup is None and mw is not None and mw.col is not None:
        start_engine()


def shutdown(*, anki_asks: bool = False) -> None:
    """Stop all that runs; what is needed again starts again. With ``anki_asks``, Anki is about to close its windows
    and stays open if the user cancels that."""
    global _client, _closed, _dialogue, _engine_setup, _persistent_undo
    _closed = True
    if _engine_setup is not None:
        _engine_setup.close()
        _engine_setup = None
        if anki_asks and mw is not None:
            mw.progress.single_shot(ENGINE_START_DELAY_MS, _go_on_with_engine, False)
    if _dialogue is not None:
        _dialogue.close()
        _dialogue = None
    listeners.closing(anki_asks)
    if _persistent_undo is not None:
        _persistent_undo.close(for_good=not anki_asks)
        if not anki_asks:  # else an Add window may stay open, whose edits only this one knows
            _persistent_undo = None
    if _client is not None:
        _client.stop()
        _client = None
    remove_output_dir()
