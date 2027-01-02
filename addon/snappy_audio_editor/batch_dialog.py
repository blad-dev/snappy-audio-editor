"""The Batch window: opened with the browser's notes, it runs the operation in Anki's background (F-BAT-06)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from contextlib import suppress
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from aqt import mw

from . import runtime
from .batch import WARN, Replaced, Report, read_request, replaced_content, run
from .editor_session import model_keeper
from .engine_install import StoppedError
from .l10n import tr, tr_later
from .presets import read_presets
from .run_dialog import RunController
from .speech_models import downloading
from .toolbar import quick_settings
from .transcription import AUTO, can_choose

if TYPE_CHECKING:
    from .contracts import BatchPreset, BatchView, BatchWarningEvent, DialogCommand, FieldGroup
    from .dialog_host import HostDialog

TITLE = tr_later("Run Audio Batch Operation")
logger = logging.getLogger(__name__)


def field_groups(col: Any, note_ids: Sequence[int]) -> list[FieldGroup]:
    """The notes' types by name, each with its fields (F-BAT-02)."""
    ids = ",".join(str(int(note_id)) for note_id in note_ids)
    types = [col.models.get(mid) for mid in col.db.list(f"select distinct mid from notes where id in ({ids})")]
    groups: list[FieldGroup] = [
        {"name": kind["name"], "fields": [field["name"] for field in kind["flds"]]} for kind in types if kind
    ]
    return sorted((group for group in groups if group["fields"]), key=lambda group: group["name"].casefold())


def view(config: dict[str, Any], notes: int, groups: list[FieldGroup]) -> BatchView:
    presets: list[BatchPreset] = []
    try:
        presets = [
            {"id": p.id, "name": p.name, "transforms": bool(p.steps), "graph": p.graph is not None}
            for p in read_presets(config)
        ]
    except ValueError as error:
        logger.warning("batch: the saved presets are not used: %s", error)
    speech = runtime.offered_languages(config)
    if len(speech["mine"]) == 1:  # whoever learns one language need not say so again
        speech["language"] = speech["mine"][0]
    return {
        "view": "batch",
        "notes": notes,
        "groups": groups,
        "presets": presets,
        "quick": quick_settings(config),
        "speech": speech,
    }


def _warns(config: dict[str, Any]) -> bool:
    return config.get(WARN) is not False


def open_batch(browser: Any, note_ids: list[int], groups: list[FieldGroup]) -> HostDialog:
    from .dialog_host import host

    controller = BatchController(browser, note_ids)
    return host().open(TITLE(), view(runtime.config(), len(note_ids), groups), controller, over=browser)


class BatchController(RunController):
    canceling = tr("Cancel requested; stopping after the current note.")
    failed = tr("Batch operation failed: {0}")
    report: Report | None = None  # once the run is over
    _replaced: Replaced | None = None  # what the user was warned of last

    def on_command(self, dialog: HostDialog, command: Any) -> None:
        super().on_command(dialog, command)
        if command["cmd"] == "batch-warning-off" and self._replaced is not None:
            self._turn_off_warning(dialog, self._replaced)

    def _turn_off_warning(self, dialog: HostDialog, replaced: Replaced) -> None:
        """At once, and Settings then shows where it is turned on again (SPEC C53). The question stays."""
        from .settings_dialog import show_setting

        try:
            runtime.save_config({**runtime.config(), WARN: False})
        except OSError as error:
            logger.warning("the warning could not be turned off", exc_info=True)
            self._stop(tr("The settings could not be saved: {0}", error.strerror or error), again=True)
            return
        self._warn(replaced)
        show_setting(WARN)

    def _warn(self, replaced: Replaced) -> None:
        event: BatchWarningEvent = {
            "type": "batch-warning",
            "field": replaced.field,
            "notes": replaced.notes,
            "total": len(self.note_ids),
            "example": replaced.example,
            "on": _warns(runtime.config()),
        }
        if self._dialog.controller is self:
            self._dialog.send(event)

    def begin(self, command: DialogCommand) -> Callable[[], Report | Replaced]:
        config = runtime.config()
        request = read_request(command, config)
        if request.operation == "transcribe" and not can_choose(
            runtime.offered_languages(config), request.parameters["language"]
        ):
            raise ValueError("Choose a language before starting.")
        assert mw is not None and mw.col is not None
        col, tools = mw.col, runtime.batch_tools(config, self.canceled)
        model_keeper().used()

        def log(line: str, report: Report) -> None:
            self.log(line, report.processed, report.total, report.failures, report.progress if report.processed else "")

        workers = runtime.background_workers()
        asks = _warns(config) and not command.get("replace")

        def work() -> Report | Replaced:
            if request.operation == "transcribe":
                self._fetch_model(request.parameters, log)
            if asks:
                replaced = replaced_content(col, self.note_ids, request, tools, self.canceled)
                if replaced is not None and not self.canceled():
                    return replaced
            return run(col, self.note_ids, request, tools, self.canceled, log, workers=workers)

        return work

    def _fetch_model(self, parameters: dict[str, Any], log: Callable[[str, Report], None]) -> None:
        """Before the first note, so that the log says what the run waits for."""
        models, told = runtime.speech_models(), -1
        language = parameters["language"]
        model = models.telling_languages_apart() if language == AUTO else models.model(language)

        def tell(percent: int) -> None:
            nonlocal told
            if percent // 20 > told:  # each is a line of the log
                told = percent // 20
                log(downloading(percent), Report(len(self.note_ids)))

        with suppress(StoppedError):  # the run then ends before its first note, and says so
            model.ensure(tell, self.canceled)

    def asks(self, result: Report | Replaced) -> bool:
        if not isinstance(result, Replaced):
            return False
        self._replaced = result
        self._warn(result)
        return True

    def end(self, result: Report) -> str:
        self.report = result
        if result.changes is not None:
            from aqt.operations import on_op_finished

            assert mw is not None
            on_op_finished(mw, SimpleNamespace(changes=result.changes), self.browser)  # type: ignore[arg-type]
        runtime.clean_up_artifacts()
        return result.summary
