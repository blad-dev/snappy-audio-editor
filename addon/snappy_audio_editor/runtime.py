"""Process-wide state in Anki: the engine client, the dialog host, paths and test-mode timing."""

from __future__ import annotations

import atexit
import functools
import importlib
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
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

from aqt import mw

from . import _GC_MS, TEST_MODE, record_work
from .errors import AQE_RUNTIME_ASSET_MISSING
from .l10n import ENGLISH, language, tr, tr_later

if TYPE_CHECKING:
    from .batch import Tools
    from .contracts import Method, SpeechSettings
    from .diagnostics import Diagnostics
    from .dialogue_model import DialogueModel
    from .downloaded_model import DownloadedModel, Together
    from .engine_client import EngineClient
    from .engine_setup import EngineSetup
    from .persistent_undo import PersistentUndo
    from .speech_models import SpeechModels

VERSION = "1.0.0b6"
ENGINE_VERSION = "0.4.0"  # and engine.lock.json's
DIAGNOSTICS_DELAY_MS = 200
ENGINE_START_DELAY_MS = 300
EDITOR_IMPORT_DELAY_MS = 350
EDITOR_IMPORT_STEP_MS = 10
# editor.py, the Batch window and what they import, each after the modules it needs itself.
EDITOR_MODULES = (
    "records",
    "sound_refs",
    "operations",
    "field_session",
    "toolbar",
    "models",
    "pause_artifacts",
    "jobs",
    "presets",
    "editor_mount",
    "graph_prefetch",
    "file_reveal",
    "file_sharing",
    "persistent_undo",
    "store_again",
    "recording",
    "review_targets",
    "stand_in",
    "reviewer",
    "new_editor",
    "editor_session",
    "add_waits",
    "readings",
    "transcription",
    "batch",
    "triggers",
    "trigger_hooks",
    "editor_fields",
    "engine_install",
    "downloaded_model",
    "speech_models",
    "editor_speech",
    "editor",
    "editor_edits",
    "editor_graph",
    "editor_files",
    "run_dialog",
    "batch_dialog",
    "export",
    "export_dialog",
    "settings",
    "settings_dialog",
)
ENGINE_STATUS = {
    "ready": tr_later("Ready"),
    "missing": tr_later("Not installed"),
    "mismatch": tr_later("Made for another version of the add-on"),
    "failed": tr_later("Stopped repeatedly"),
    "stopped": tr_later("Stopped"),
}
DIALOG_HOST_DELAY_MS = 3000
ORIGINAL_DELAY_MS = 1000
CLEAN_UP_DELAY_MS = 10_000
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
_speech: SpeechModels | None = None
_diagnostics_lock = threading.Lock()
logger = logging.getLogger(__name__)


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
    editor = sys.modules.get(f"{__package__}.editor")
    if editor is not None:
        editor.on_engine_note(note)
    settings = sys.modules.get(f"{__package__}.settings_dialog")
    if settings is not None:
        settings.on_engine_status(engine_status())


def config() -> dict[str, Any]:
    assert mw is not None
    return with_new_buttons(mw.addonManager.getConfig(__name__) or {})


def with_new_buttons(saved: dict[str, Any]) -> dict[str, Any]:
    """A button that came after the user chose theirs is shown until they hide it (SPEC C69, C81). Whoever hid all of
    them wants no toolbar."""
    version, buttons = saved.get("_config_version"), saved.get("visible_editor_buttons")
    if not isinstance(version, int) or version >= 6:
        return saved
    new = {**saved, "_config_version": 6}
    if isinstance(buttons, list) and buttons:
        came = ((4, "aqe:declick"), (5, "aqe:dereverb"), (6, "aqe:transcribe"))
        later = [button for when, button in came if version < when and button not in buttons]
        new["visible_editor_buttons"] = [*buttons, *later]
    return new


def save_config(new: dict[str, Any]) -> None:
    """Store the settings; what is open goes on with them."""
    assert mw is not None
    before = _review_setting()
    mw.addonManager.writeConfig(__name__, new)
    diagnostics().set_debug(bool(new.get("debug_logging")))
    diagnostics().texts = _log_texts(new)
    if _client is not None:
        background_workers()
    from . import dialog_host, editor, l10n, reviewer, settings_dialog  # not at Anki's start (P8)

    if l10n.changed():
        dialog_host.host().renew()
    editor.on_settings_saved()
    settings_dialog.on_settings_saved()
    if _review_setting() != before:
        reviewer.on_setting_changed()


def _review_setting() -> bool:
    return bool(config().get("enable_reviewer_editor"))


def web_url(name: str) -> str:
    """The script ``name``, in the user's language: each has a build of its own."""
    assert mw is not None
    folder = "" if language() == ENGLISH else f"{language()}/"
    return f"/_addons/{mw.addonManager.addonFromModule(__name__)}/web/{folder}{name}"


def _log_texts(config: dict[str, Any]) -> bool:
    """A tester's wish. It does not go on in the version after the experimental one, which offers no switch for it."""
    return ".dev" in VERSION and bool(config.get("log_note_texts"))


def diagnostics() -> Diagnostics:
    """The logs and what else a support report needs (F-RUN-02)."""
    global _diagnostics
    with _diagnostics_lock:
        if _diagnostics is None:
            from .diagnostics import Diagnostics

            started = Diagnostics(ADDON_DIR, PACKAGE)
            started.on_error = _tell_of_error
            started.start(debug=bool(config().get("debug_logging")), before=_early.end)
            started.texts = _log_texts(config())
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
def _start_diagnostics() -> None:
    """On a thread of its own: it reads and writes files, and a slow disk once took 49 ms (P7)."""
    threading.Thread(target=diagnostics, name="snappy-diagnostics", daemon=True).start()


def _tell_of_error(record: logging.LogRecord) -> None:
    """An error of ours, on any thread: the user may be told of it (SPEC C75)."""

    def tell() -> None:
        from . import error_window

        try:
            error_window.heard(record)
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


def speech_models() -> SpeechModels:
    global _speech
    if _speech is None:
        from .speech_models import SpeechModels, card_plugin

        _speech = SpeechModels(USER_FILES / "models", plugin=card_plugin(target()))
    return _speech


def card_answered(reply: Mapping[str, Any]) -> None:
    """After speech was to be written down on the graphics card. If it could not be, or the engine ended over it, the
    processor does it until Anki's next start, and the user hears of it once."""
    from .errors import AQE_RUNTIME_ENGINE_STOPPED

    models = speech_models()
    error = reply.get("error") or {}
    why = (
        reply["ok"].get("card_failed")
        if "ok" in reply
        else error.get("code") == AQE_RUNTIME_ENGINE_STOPPED and error.get("message")
    )
    if not why or models.card_failed:
        return
    models.card_failed = str(why)
    logger.warning("the graphics card could not be used: %s", why)
    run_on_main(_tell_of_card)


def _tell_of_card() -> None:
    from aqt.utils import tooltip

    tooltip(
        tr("The graphics card could not be used. Until Anki's next start the processor does the work."), period=6000
    )


def offered_languages(config: Mapping[str, Any]) -> SpeechSettings:
    """What a window of Transcribe chooses a language from."""
    from .l10n import language
    from .transcription import my_languages

    known = speech_models().languages()
    return {"languages": known, "locale": language(), "mine": my_languages(config, known)}


def speech_settings(config: Mapping[str, Any]) -> SpeechSettings:
    """The same, for the window Settings."""
    models = speech_models()
    told = offered_languages(config)
    told["card"] = models.has_card_plugin()
    if models.card_failed:
        told["card_failed"] = models.card_failed
    return told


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


def batch_tools(
    config: dict[str, Any],
    canceled: Callable[[], bool] = lambda: False,
    tell: Callable[[int, int], None] = lambda _percent, _size: None,
) -> Tools:
    """What Batch and the triggers work with, for a thread of theirs. ``tell``: see ``_hear``."""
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
        hear=lambda path, language: _hear(path, language, config, canceled, tell),
    )


def _hear(
    path: Path,
    language: str,
    config: dict[str, Any],
    canceled: Callable[[], bool],
    tell: Callable[[int, int], None],
) -> str:
    """What is said in a file, for a thread, which fetches a missing model: ``tell`` hears how many percent of how many
    bytes have come. Japanese has its readings in brackets."""
    from .batch import EngineError
    from .readings import bracketed, wanted
    from .speech_models import at_clip
    from .transcription import AUTO, my_languages, spoken

    models = speech_models()

    def ask(method: Method, model: DownloadedModel | Together, params: Callable[[], dict[str, Any]]) -> Any:
        model.ensure(lambda percent: tell(percent, model.size), canceled, again=False)
        full = params()
        reply = engine_call(method, full, gives_up=canceled)
        if "card" in full:
            card_answered(reply)
        if "ok" not in reply:
            raise EngineError(reply.get("error") or {})
        return reply["ok"]

    if language == AUTO:
        apart = models.telling_languages_apart()
        among = {**at_clip(path, apart), "among": my_languages(config, models.languages())}
        found = ask("spoken_language", apart, lambda: among)["language"]
        if found is None:
            return ""
        language = found
    listener = models.listener(language, config)
    clip = at_clip(path, listener.model)
    text = spoken(ask("transcribe", listener.model, lambda: {**clip, **models.asked(listener)})["words"])
    if not text or not wanted(config, language):
        return text
    return bracketed(ask("readings", models.dictionary(), lambda: models.asked_for_readings(text))["parts"])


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
    settings = sys.modules.get(f"{__package__}.settings_dialog")
    if settings is not None and _client is not None:
        settings.on_engine_status(engine_status())


def on_main_window_did_init() -> None:
    assert mw is not None
    _add_tools_menu()
    mw.progress.single_shot(DIAGNOSTICS_DELAY_MS, _start_diagnostics, False)
    mw.progress.single_shot(ENGINE_START_DELAY_MS, _import_engine, False)
    mw.progress.single_shot(EDITOR_IMPORT_DELAY_MS, _import_editor, False)
    mw.progress.single_shot(DIALOG_HOST_DELAY_MS, _prepare_dialog_host, False)
    mw.progress.single_shot(ORIGINAL_DELAY_MS, _look_for_original, False)
    mw.progress.single_shot(CLEAN_UP_DELAY_MS, clean_up_artifacts, False)


@main_thread_work("engine_import")
def _import_engine() -> None:
    """What the engine client needs, as a step of its own (P7)."""
    assert mw is not None
    from . import contracts, errors  # noqa: F401

    mw.progress.single_shot(0, _start_engine, False)


@main_thread_work("engine_start")
def _start_engine() -> None:
    if engine_path().is_file() or engine_setup().ensure():  # its modules are loaded only when they are needed
        client()


@main_thread_work("editor_import")
def _import_editor() -> None:
    """The editor code while Anki is idle instead of at the first note: 4-7 ms in all, so a module at a time (P7)."""
    assert mw is not None
    name = next((name for name in EDITOR_MODULES if f"{__package__}.{name}" not in sys.modules), None)
    if name is not None:
        importlib.import_module(f".{name}", __package__)
        mw.progress.single_shot(EDITOR_IMPORT_STEP_MS, _import_editor, False)


@main_thread_work("look_for_original")
def _look_for_original() -> None:
    from .first_start import look_for_original
    from .second_copy import look_for_second_copy

    look_for_original()
    look_for_second_copy()


def _add_tools_menu() -> None:
    from aqt.qt import QMenu

    def reviewer() -> Any:
        from . import reviewer

        return reviewer

    assert mw is not None
    menu = QMenu("Snappy Audio Editor", mw)
    toggle = menu.addAction("")  # its text comes with the menu: Anki's start waits for nothing it does not need (P8)
    assert toggle is not None
    menu.aboutToShow.connect(lambda: reviewer().refresh(toggle))
    toggle.triggered.connect(lambda: reviewer().toggle())
    menu.addSeparator()
    action = menu.addAction(tr("Settings"))
    assert action is not None
    menu.aboutToShow.connect(lambda: action.setText(tr("Settings")))
    action.triggered.connect(lambda: open_settings())
    mw.form.menuTools.addMenu(menu)
    mw.addonManager.setConfigAction(__name__, open_settings)


def open_settings() -> bool:
    from .settings_dialog import open_settings

    open_settings()
    return True  # to Anki's Config button (F-ENT-03): done, no JSON editor


@main_thread_work("dialog_host.prepare")
def _prepare_dialog_host() -> None:
    from . import dialog_host

    dialog_host.host().prepare()


def release_files() -> None:
    """Before Anki replaces or deletes the add-on's folder: Windows deletes no file in use. What is needed again
    starts again."""
    shutdown()
    if _diagnostics is not None:
        _diagnostics.release_files()


def on_profile_did_open() -> None:
    """Another profile: a download that closing the last one ended goes on. The first profile's start does its own."""
    if _closed and mw is not None:
        mw.progress.single_shot(ENGINE_START_DELAY_MS, _start_engine, False)


def _go_on_with_engine() -> None:
    """The user cancelled quitting: the download that it ended goes on."""
    if _engine_setup is None and mw is not None and mw.col is not None:
        _start_engine()


def shutdown(*, anki_asks: bool = False) -> None:
    """Stop all that runs; what is needed again starts again. With ``anki_asks``, Anki is about to close its windows
    and stays open if the user cancels that."""
    global _client, _closed, _dialogue, _engine_setup, _persistent_undo, _speech
    _closed = True
    if _engine_setup is not None:
        _engine_setup.close()
        _engine_setup = None
        if anki_asks and mw is not None:
            mw.progress.single_shot(ENGINE_START_DELAY_MS, _go_on_with_engine, False)
    if _dialogue is not None:
        _dialogue.close()
        _dialogue = None
    if _speech is not None:
        _speech.close()
        _speech = None
    editors = sys.modules.get(f"{__package__}.editor")
    if editors is not None:
        editors.stop_all()
    dialogs = sys.modules.get(f"{__package__}.dialog_host")
    if dialogs is not None:
        dialogs.host().shutdown(anki_asks=anki_asks)
    triggers = sys.modules.get(f"{__package__}.trigger_hooks")
    if triggers is not None:
        triggers.shutdown()
    recording = sys.modules.get(f"{__package__}.recording")
    if recording is not None:
        recording.shutdown()
    unstored = sys.modules.get(f"{__package__}.store_again")
    if unstored is not None:
        unstored.close()
    if _persistent_undo is not None:
        _persistent_undo.close(for_good=not anki_asks)
        if not anki_asks:  # else an Add window may stay open, whose edits only this one knows
            _persistent_undo = None
    if _client is not None:
        _client.stop()
        _client = None
    remove_output_dir()
