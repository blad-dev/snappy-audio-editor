"""What happens once Anki's window is there: the menu, and each part of the add-on loaded while Anki is idle.

The one module that knows both what there is once (runtime.py) and who wants to hear of it."""

from __future__ import annotations

import importlib
import logging
import sys
from typing import Any

from aqt import mw

from . import runtime
from .l10n import tr
from .runtime import main_thread_work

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
    "editor_fields",
    "editor",
    "editor_edits",
    "editor_graph",
    "editor_files",
    "batch",
    "run_dialog",
    "batch_dialog",
    "export",
    "export_dialog",
    "triggers",
    "trigger_hooks",
    "settings",
    "settings_dialog",
)
DIALOG_HOST_DELAY_MS = 3000
ORIGINAL_DELAY_MS = 1000
CLEAN_UP_DELAY_MS = 10_000


def on_main_window_did_init() -> None:
    assert mw is not None
    _listen()
    _add_tools_menu()
    mw.progress.single_shot(runtime.DIAGNOSTICS_DELAY_MS, runtime.start_diagnostics, False)
    mw.progress.single_shot(runtime.ENGINE_START_DELAY_MS, _import_engine, False)
    mw.progress.single_shot(EDITOR_IMPORT_DELAY_MS, _import_editor, False)
    mw.progress.single_shot(DIALOG_HOST_DELAY_MS, _prepare_dialog_host, False)
    mw.progress.single_shot(ORIGINAL_DELAY_MS, _look_for_original, False)
    mw.progress.single_shot(CLEAN_UP_DELAY_MS, runtime.clean_up_artifacts, False)


@main_thread_work("engine_import")
def _import_engine() -> None:
    """What the engine client needs, as a step of its own (P7)."""
    assert mw is not None
    from . import contracts, errors  # noqa: F401

    mw.progress.single_shot(0, runtime.start_engine, False)


def _listen() -> None:
    listeners = runtime.listeners
    listeners.settings_saved = _on_settings_saved
    listeners.engine_note = _on_engine_note
    listeners.engine_state = _on_engine_state
    listeners.error = _on_error
    listeners.closing = _on_closing


def _loaded(name: str) -> Any:
    """Our module ``name`` if something has used it; to tell it something is no reason to load it."""
    return sys.modules.get(f"{__package__}.{name}")


def _on_settings_saved(before: dict[str, Any], now: dict[str, Any]) -> None:
    """What is open goes on with them."""
    from . import dialog_host, editor, l10n, reviewer, settings_dialog  # not at Anki's start (P8)

    if l10n.changed():
        dialog_host.host().renew()
    editor.on_settings_saved()
    settings_dialog.on_settings_saved()
    if bool(now.get("enable_reviewer_editor")) != bool(before.get("enable_reviewer_editor")):
        reviewer.on_setting_changed()


def _on_engine_note(note: str) -> None:
    if (editor := _loaded("editor")) is not None:
        editor.on_engine_note(note)


def _on_engine_state() -> None:
    if (settings := _loaded("settings_dialog")) is not None:
        settings.on_engine_status(runtime.engine_status())


def _on_error(record: logging.LogRecord) -> None:
    from . import error_window

    error_window.heard(record)


def _on_closing(anki_asks: bool) -> None:
    if (editors := _loaded("editor")) is not None:
        editors.stop_all()
    if (dialogs := _loaded("dialog_host")) is not None:
        dialogs.host().shutdown(anki_asks=anki_asks)
    if (triggers := _loaded("trigger_hooks")) is not None:
        triggers.shutdown()
    if (recording := _loaded("recording")) is not None:
        recording.shutdown()
    if (unstored := _loaded("store_again")) is not None:
        unstored.close()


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
