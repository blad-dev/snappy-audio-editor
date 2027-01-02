"""Transcribe: write down what is said in the field's file, and put the text where the user wants it."""

from __future__ import annotations

import threading
import weakref
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aqt import mw
from aqt.qt import QApplication

from . import runtime
from .editor_fields import follow, write_field
from .editor_session import (
    COMMAND_FAILED,
    REFERENCED_AUDIO_MISSING,
    EditorSession,
    current_config,
    is_index,
    send,
    send_error,
    send_status,
    session_of,
)
from .engine_install import InstallError, StoppedError
from .errors import (
    AQE_AUDIO_PROCESSING_FAILED,
    AQE_MEDIA_REFERENCED_AUDIO_MISSING,
    AQE_RUNTIME_ASSET_MISSING,
)
from .field_session import FieldSession
from .l10n import language as ui_language
from .l10n import tr
from .speech_models import downloading
from .transcription import (
    ALWAYS_ADD,
    CLIPBOARD,
    Choice,
    compare,
    has_text,
    remembered,
    spoken,
    with_choice,
    with_text,
)

if TYPE_CHECKING:
    from .contracts import SpeechSettings, TranscribedEvent

TO_CLIPBOARD = -1


def speech_settings(note: Any, config: dict[str, Any]) -> SpeechSettings:
    """What the page needs for Transcribe; a field that is gone or was renamed since is not offered again."""
    settings: SpeechSettings = {"languages": runtime.speech_languages(), "locale": ui_language()}
    choice = remembered(config, note.mid)
    if choice is not None and choice.language in settings["languages"]:
        settings["language"] = choice.language
        names = list(note.keys())
        if choice.to == CLIPBOARD:
            settings["to"] = TO_CLIPBOARD
        elif choice.to in names:
            settings["to"] = names.index(choice.to)
    return settings


def _is_target(editor: Any, to: object) -> bool:
    return to == TO_CLIPBOARD or (is_index(to) and to < len(editor.note.fields))  # type: ignore[operator]


def transcribe(
    editor: Any, session: EditorSession, fs: FieldSession, language: object, to: object, check: bool = False
) -> None:
    """``check``: the user wants to know whether the field's words are what is said; nothing is written unasked."""
    assert mw is not None and mw.col is not None
    if not isinstance(language, str) or language not in runtime.speech_languages() or not _is_target(editor, to):
        return
    assert isinstance(to, int)
    source = Path(mw.col.media.dir()) / fs.current_filename
    if not source.is_file():
        send_error(editor, session.token, fs.ord, REFERENCED_AUDIO_MISSING(), AQE_MEDIA_REFERENCED_AUDIO_MISSING)
        return
    _keep_choice(editor, language, to)
    if check and (to == TO_CLIPBOARD or not has_text(editor.note.fields[to])):
        send_status(editor, session.token, fs.ord, "info", tr("The field has no text to check."))
        return
    token, generation = session.token, fs.begin_edit(fs.state)  # as an edit: Stop ends it, and Add waits for it
    editor_ref = weakref.ref(editor)
    model = runtime.speech_models().model(language)

    def here() -> tuple[Any, EditorSession] | None:
        """The editor, if it still shows the file, unchanged, and nobody has pressed Stop."""
        editor = editor_ref()
        session = session_of(editor)
        if editor is None or session is None or session.token != token or not fs.is_current(generation):
            return None
        return editor, session

    def failed(text: str, code: str) -> None:
        if (found := here()) is not None:
            fs.abandon(generation)
            send_error(found[0], token, fs.ord, text, code)

    def tell(text: str) -> None:
        if (found := here()) is not None:
            send_status(found[0], token, fs.ord, "processing", text)

    def listen() -> None:
        if (found := here()) is None:
            return
        tell(tr("Transcribing..."))
        params = {"path": str(source), "model": "tinyasr", "model_file": str(model.path), "language": language}
        found[1].requests[fs.key] = runtime.client().request("transcribe", params, key=fs.key, callback=heard)

    def heard(reply: dict[str, Any]) -> None:
        if (found := here()) is None:
            return
        editor, session = found
        session.requests.pop(fs.key, None)
        if "ok" not in reply:
            error = reply.get("error", {})
            failed(str(error.get("message", COMMAND_FAILED())), str(error.get("code", AQE_AUDIO_PROCESSING_FAILED)))
            return
        fs.abandon(generation)
        text = spoken(reply["ok"]["words"])
        if not text:
            send_status(editor, token, fs.ord, "info", tr("No speech was recognized."))
            return
        _bring(editor, session, fs.ord, to, text, check)

    def fetch() -> None:
        try:
            model.ensure(
                lambda percent: runtime.run_on_main(lambda: tell(downloading(percent))),
                lambda: not fs.is_current(generation),
            )
        except InstallError as error:
            text = str(error)
            runtime.run_on_main(lambda: failed(text, AQE_RUNTIME_ASSET_MISSING))
        except StoppedError:
            pass  # Stop, or another note: both have said so
        else:
            runtime.run_on_main(listen)

    if model.ready():
        listen()
    else:
        threading.Thread(target=fetch, name="snappy-recognition-model", daemon=True).start()


def _keep_choice(editor: Any, language: str, to: int) -> None:
    """For the next note of this type. Not through ``save_config``: that would build this page's toolbar anew."""
    assert mw is not None
    config = current_config()
    name = CLIPBOARD if to == TO_CLIPBOARD else list(editor.note.keys())[to]
    if remembered(config, editor.note.mid) != (choice := Choice(language, name)):
        mw.addonManager.writeConfig(__name__, with_choice(config, editor.note.mid, choice))


def _bring(editor: Any, session: EditorSession, ord_: int, to: int, text: str, check: bool) -> None:
    """Nothing can be lost in a field without words: it gets the text at once. Otherwise the user sees it first."""
    field = "" if to == TO_CLIPBOARD else editor.note.fields[to]
    if to != TO_CLIPBOARD and not check and (not has_text(field) or current_config().get(ALWAYS_ADD) is True):
        write_text(editor, session, ord_, to, text, "add")
        return
    event: TranscribedEvent = {"type": "transcribed", "note": session.token, "ord": ord_, "text": text, "to": to}
    if (found := compare(field, text)) is not None:
        if check and found.percent == 100:
            send_status(editor, session.token, ord_, "info", tr("The text matches the recording."))
            return
        event["match"] = {
            "percent": found.percent,
            "parts": [{"text": text, "only": only} if only else {"text": text} for text, only in found.parts],
        }
    send(editor, event)


def write_text(editor: Any, session: EditorSession, ord_: int, to: object, text: object, how: object) -> None:
    if not _is_target(editor, to) or not isinstance(text, str) or not text.strip() or how not in ("add", "replace"):
        return
    assert isinstance(to, int) and isinstance(how, str)
    if to == TO_CLIPBOARD:
        clipboard = QApplication.clipboard()
        assert clipboard is not None
        clipboard.setText(text.strip())
        send_status(editor, session.token, ord_, "info", tr("Copied the text."))
        return
    before = editor.note.fields[to]
    after = with_text(before, text.strip(), how)
    _write(editor, session, to, after)
    session.wrote = (to, before, after)
    name = list(editor.note.keys())[to]
    send(
        editor,
        {
            "type": "status",
            "note": session.token,
            "ord": ord_,
            "kind": "info",
            "text": tr("Wrote the text into {0}.", name),
            "wrote": True,
        },
    )


def take_back(editor: Any, session: EditorSession, ord_: int) -> None:
    """The field as it was before the last text, unless the user has changed it since: then it stays."""
    if session.wrote is None:
        return
    (to, before, after), session.wrote = session.wrote, None
    if to >= len(editor.note.fields) or editor.note.fields[to] != after:
        send_status(editor, session.token, ord_, "info", tr("The field was changed since, so it stays as it is."))
        return
    _write(editor, session, to, before)
    send_status(editor, session.token, ord_, "info", tr("Removed the text again."))


def _write(editor: Any, session: EditorSession, to: int, html: str) -> None:
    write_field(editor, to, html)
    if to in session.fields:
        follow(editor, session, to, shown=html)
