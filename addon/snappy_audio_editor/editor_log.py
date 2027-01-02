"""The editor's steps in the log: what the page, Anki and we did at a note, in which order and when (SPEC F-RUN-02).

Most faults of an editor are two steps in an unlucky order, which a user can describe to nobody. The log has all that
helps to find them, the files' names, too, but of a note's text only how long it is: people post it. A tester of an
experimental version can have the texts in it. Settings says all that beside the switches (owner, 2027-01-02)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from typing import Any

from . import runtime

log = logging.getLogger(__name__)
# What may be said of a command as it is, when it is a text. Of any other only its length: a new one is not forgotten.
OPEN = {"cmd", "copied", "filename", "how", "id", "mid", "model", "name", "note", "op", "take"}
# What Anki's page tells of its fields. The classic one adds the note and the text.
_ANKIS = re.compile(r"(key|blur|focus):(\d+)(?::(\d+):(.*))?|saved", re.DOTALL)


def quiet(value: Any, key: str = "") -> Any:
    if isinstance(value, str):
        return value if key in OPEN else f"<{len(value)}>"
    if isinstance(value, dict):
        return {name: quiet(each, name) for name, each in value.items()}
    return [quiet(each) for each in value] if isinstance(value, list) else value


def _letters(fields: Sequence[str] | None) -> Any:
    if fields is None or runtime.diagnostics().texts:
        return fields
    return [len(text) for text in fields]


def command(said: dict[str, Any]) -> None:
    if log.isEnabledFor(logging.DEBUG):
        log.debug("page: %s", json.dumps(said if runtime.diagnostics().texts else quiet(said), ensure_ascii=False))


def ankis(message: str) -> None:
    """What Anki's page says to Anki, if it is about its fields."""
    if log.isEnabledFor(logging.DEBUG) and (found := _ANKIS.fullmatch(message)):
        what, ord_, note, text = found.groups()
        whole = note is None or runtime.diagnostics().texts
        log.debug("Anki's page: %s", message if whole else f"{what}:{ord_}, note {note}, {len(text)} letters")


def shows(note: Any, fields: Sequence[str]) -> None:
    log.debug("note %s is shown, letters %s", note.id, _letters(fields))


def writes(note: Any, fields: Sequence[str], changed: Sequence[int]) -> None:
    log.debug("we write field %s of note %s, letters %s", list(changed), note.id, _letters(fields))


def stored(note: Any, fields: Sequence[str] | None) -> None:
    """``None``: the page has to read the note anew."""
    log.debug("note %s has changed, letters %s", note.id, _letters(fields))
