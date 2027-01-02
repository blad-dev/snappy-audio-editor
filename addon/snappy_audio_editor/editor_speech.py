"""Transcribe: write down what is said in the field's file, and put the text where the user wants it."""

from __future__ import annotations

import functools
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
    once_saved,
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
from .l10n import tr
from .readings import ON as READINGS
from .readings import bracketed, shows_brackets, wanted
from .speech_models import at_clip, downloading
from .transcription import (
    ALWAYS_ADD,
    AUTO,
    CLIPBOARD,
    Choice,
    can_choose,
    compare,
    has_text,
    remembered,
    spoken,
    with_choice,
    with_text,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from .contracts import Method, SpeechSettings, TextPart, TimedWord, TranscribedEvent, WordsEvent, WrittenEvent
    from .downloaded_model import DownloadedModel, Together

TO_CLIPBOARD = -1


def speech_settings(note: Any, config: dict[str, Any]) -> SpeechSettings:
    """What the page needs for Transcribe; a field that is gone or was renamed since is not offered again."""
    settings = runtime.offered_languages(config)
    settings["two_lines"] = config.get("words_in_two_lines") is True
    choice = remembered(config, note.mid)
    if choice is not None and can_choose(settings, choice.language):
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
    editor: Any,
    session: EditorSession,
    fs: FieldSession,
    language: object,
    to: object,
    check: bool = False,
    show: bool = False,
) -> None:
    """``check``: the user wants to know whether the field's words are what is said; nothing is written unasked.
    ``show``: they only want to see the words under the pitch curve."""
    assert mw is not None and mw.col is not None
    offered = runtime.offered_languages(current_config())
    if not can_choose(offered, language) or not _is_target(editor, to):
        # Settings or the note type have changed since.
        send_status(editor, session.token, fs.ord, "info", tr("Choose the language and the field again."))
        return
    assert isinstance(to, int) and isinstance(language, str)
    source = Path(mw.col.media.dir()) / fs.current_filename
    if not source.is_file():
        send_error(editor, session.token, fs.ord, REFERENCED_AUDIO_MISSING(), AQE_MEDIA_REFERENCED_AUDIO_MISSING)
        return
    if not show:
        _keep_choice(editor, language, to)
    if check and (to == TO_CLIPBOARD or not has_text(editor.note.fields[to])):
        send_status(editor, session.token, fs.ord, "info", tr("The field has no text to check."))
        return
    filename = fs.current_filename
    token, generation = session.token, fs.begin_edit(fs.state)  # as an edit: Stop ends it, and Add waits for it
    editor_ref = weakref.ref(editor)
    models = runtime.speech_models()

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

    def ask(
        method: Method,
        model: DownloadedModel | Together,
        params: Callable[[], dict[str, Any]],
        then: Callable[[Any], None],
        *,
        at_once: bool = True,
    ) -> None:
        """Ask the engine, with a model that is fetched first if it is not there yet. Not ``at_once``: ``params``
        takes a while."""

        def request(params: dict[str, Any]) -> None:
            if (found := here()) is None:
                return
            tell(tr("Transcribing..."))
            found[1].requests[fs.key] = runtime.client().request(
                method, params, key=fs.key, callback=functools.partial(answered, "card" in params)
            )

        def answered(on_card: bool, reply: dict[str, Any]) -> None:
            if (found := here()) is None:
                return
            found[1].requests.pop(fs.key, None)
            if on_card:
                runtime.card_answered(reply)
            if "ok" in reply:
                then(reply["ok"])
                return
            error = reply.get("error", {})
            failed(str(error.get("message", COMMAND_FAILED())), str(error.get("code", AQE_AUDIO_PROCESSING_FAILED)))

        def fetch() -> None:
            try:
                model.ensure(
                    lambda percent: runtime.run_on_main(lambda: tell(downloading(percent, model.size))),
                    lambda: not fs.is_current(generation),
                )
                told = params()
            except (InstallError, OSError) as error:
                text = str(error)
                runtime.run_on_main(lambda: failed(text, AQE_RUNTIME_ASSET_MISSING))
            except StoppedError:
                pass  # Stop, or another note: both have said so
            else:
                runtime.run_on_main(lambda: request(told))

        if model.ready() and at_once:
            request(params())
        else:
            threading.Thread(target=fetch, name="snappy-recognition-model", daemon=True).start()

    def listen(language: str) -> None:
        listener = models.listener(language, current_config())

        def asked() -> dict[str, Any]:
            return {**at_clip(source, listener.model), **models.asked(listener)}

        def then(answer: Any) -> None:
            heard(answer, language)

        ask("transcribe", listener.model, asked, then, at_once=listener.card is None)

    def found_out(answer: Any) -> None:
        if answer["language"] is None:
            heard({"words": []}, "")
        else:
            listen(answer["language"])

    def heard(answer: Any, language: str) -> None:
        found = here()
        assert found is not None  # asked just now, on this thread
        editor, _ = found
        text = spoken(answer["words"])
        if text:
            send(editor, words_event(token, fs.ord, filename, answer["words"]))
        if text and not show and wanted(current_config(), language):
            read = functools.partial(models.asked_for_readings, text)
            ask(
                "readings", models.dictionary(), read, lambda told: bring(text, bracketed(told["parts"])), at_once=False
            )
        elif text and not show:
            bring(text, text)
        else:
            fs.abandon(generation)
            send_status(editor, token, fs.ord, "info", "" if text else tr("No speech was recognized."))

    def bring(text: str, read: str) -> None:
        def work() -> None:
            if (found := here()) is not None:
                fs.abandon(generation)
                _bring(*found, fs.ord, to, text, check, read)

        once_saved(editor_ref(), work)  # the user may have typed in that field meanwhile

    if language == AUTO:
        apart = models.telling_languages_apart()
        ask("spoken_language", apart, lambda: {**at_clip(source, apart), "among": offered["mine"]}, found_out)
    else:
        listen(language)


def words_event(token: str, ord_: int, filename: str, words: Iterable[Mapping[str, Any]]) -> WordsEvent:
    """For the row under the pitch curve, and the word that is heard (C86)."""
    timed: list[TimedWord] = [
        {"text": text, "start_ms": int(word["start_ms"]), "end_ms": int(word["end_ms"])}
        for word in words
        if (text := str(word["text"]).strip())
    ]
    return {"type": "words", "note": token, "ord": ord_, "filename": filename, "words": timed}


def _keep_choice(editor: Any, language: str, to: int) -> None:
    """For the next note of this type. Not through ``save_config``: that would build this page's toolbar anew."""
    assert mw is not None
    config = current_config()
    name = CLIPBOARD if to == TO_CLIPBOARD else list(editor.note.keys())[to]
    if remembered(config, editor.note.mid) != (choice := Choice(language, name)):
        mw.addonManager.writeConfig(__name__, with_choice(config, editor.note.mid, choice))


def _bring(editor: Any, session: EditorSession, ord_: int, to: int, text: str, check: bool, read: str) -> None:
    """Nothing can be lost in a field without words: it gets the text at once. Otherwise the user sees it first.
    ``read``: the text with its readings, if it has any; they are not compared."""
    field = "" if to == TO_CLIPBOARD else editor.note.fields[to]
    if to != TO_CLIPBOARD and not check and (not has_text(field) or current_config().get(ALWAYS_ADD) is True):
        write_text(editor, session, ord_, to, read, "add")
        return
    event: TranscribedEvent = {"type": "transcribed", "note": session.token, "ord": ord_, "text": read, "to": to}
    if (found := compare(field, text)) is not None:
        if check and found.percent == 100:
            send_status(editor, session.token, ord_, "info", tr("The text matches the recording."))
            return
        parts: list[TextPart] = [{"text": text} for text, _ in found.parts]
        for part, (_, only) in zip(parts, found.parts, strict=True):
            if only:
                part["only"] = only
        event["match"] = {"percent": found.percent, "parts": parts}
    send(editor, event)


def not_now(editor: Any, session: EditorSession, ord_: int, to: object, text: object) -> None:
    """The text could not be written: its window opens again, as no field has it yet."""
    shown = to if isinstance(to, int) and _is_target(editor, to) else TO_CLIPBOARD
    send(editor, {"type": "transcribed", "note": session.token, "ord": ord_, "text": str(text), "to": shown})


def write_text(editor: Any, session: EditorSession, ord_: int, to: object, text: object, how: object) -> None:
    if not _is_target(editor, to) or how not in ("add", "replace"):
        not_now(editor, session, ord_, to, text)
        return
    assert isinstance(to, int) and isinstance(how, str) and isinstance(text, str)
    if to == TO_CLIPBOARD:
        clipboard = QApplication.clipboard()
        assert clipboard is not None
        clipboard.setText(text.strip())
        send_status(editor, session.token, ord_, "info", tr("Copied the text."))
        return
    before, name = editor.note.fields[to], list(editor.note.keys())[to]
    ruby = current_config().get(READINGS) is not False and not shows_brackets(editor.note.note_type(), name)
    after = with_text(before, text.strip(), how, ruby=ruby)
    _write(editor, session, ord_, to, after, added=after[len(before) :] if after.startswith(before) else "")
    session.wrote[ord_] = (to, before, after)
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
    to, before, after = session.wrote.pop(ord_, (0, "", None))
    if after is None or to >= len(editor.note.fields) or editor.note.fields[to] != after:
        send_status(editor, session.token, ord_, "info", tr("The field was changed since, so it stays as it is."))
        return
    _write(editor, session, ord_, to, before)
    send_status(editor, session.token, ord_, "info", tr("Removed the text again."))


def _write(editor: Any, session: EditorSession, ord_: int, to: int, html: str, *, added: str = "") -> None:
    """``added``: what is new at the field's end, if that is all that changes."""
    write_field(editor, to, html)
    written: WrittenEvent = {"type": "written", "note": session.token, "ord": ord_, "to": to, "html": added or html}
    if added:
        written["added"] = True
    send(editor, written)
    if to in session.fields:
        follow(editor, session, to, shown=html)
