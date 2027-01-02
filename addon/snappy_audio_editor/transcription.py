"""What was heard, on its way into a field. Pure: no Anki."""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

CHOICES = "transcribe_choices"
ALWAYS_ADD = "transcribe_always_adds"
# In place of a field's name. No field can be called that: Anki allows no colon in one.
CLIPBOARD = ":clipboard"

_QUOTED = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
# What a field can hold besides text, and what must outlive a new text.
_MEDIA = re.compile(
    rf"\[sound:[^\]]*\]|<(video|audio|object|svg|picture)\b{_QUOTED}>.*?</\1\s*>|<(?:img|embed)\b{_QUOTED}>",
    re.IGNORECASE | re.DOTALL,
)
_TAG = re.compile(rf"</?[a-z]{_QUOTED}>|<!--.*?-->", re.IGNORECASE | re.DOTALL)
_LINE_ENDS = re.compile(r"(?:<br\s*/?>|</(?:div|p|ul|ol|li|table|blockquote|h[1-6]|pre)\s*>)\s*$", re.IGNORECASE)


class Choice(NamedTuple):
    """What the user chose for a note type; ``to``: a field's name, or ``CLIPBOARD``."""

    language: str
    to: str


def spoken(words: Iterable[Mapping[str, Any]]) -> str:
    """The words as one text: a space between two of them, unless the language writes none."""
    text = ""
    for word in words:
        if part := str(word["text"]).strip():
            text += part if not text or word.get("joined") else f" {part}"
    return text


def has_text(field_html: str) -> bool:
    """Whether the user would lose words if the field got others; sounds and pictures are none."""
    return bool(html.unescape(_TAG.sub("", _MEDIA.sub("", field_html))).strip())


def with_text(field_html: str, text: str, how: str) -> str:
    """``field_html`` with ``text`` at its end, or in the place of its words (``how``: "add" or "replace")."""
    new = "<br>".join(html.escape(line, quote=False) for line in text.splitlines())
    media = [found.group() for found in _MEDIA.finditer(field_html)]
    if how == "replace":
        return f"{new}<br>{' '.join(media)}" if media else new
    if not media and not has_text(field_html):
        return new
    return f"{field_html}{'' if _LINE_ENDS.search(field_html) else '<br>'}{new}"


def remembered(config: Mapping[str, Any], note_type: int) -> Choice | None:
    choices = config.get(CHOICES)
    one = choices.get(str(note_type)) if isinstance(choices, dict) else None
    if not isinstance(one, dict) or not isinstance(one.get("language"), str) or not isinstance(one.get("to"), str):
        return None
    return Choice(one["language"], one["to"])


def with_choice(config: Mapping[str, Any], note_type: int, choice: Choice) -> dict[str, Any]:
    """``config`` in which the note type has ``choice``."""
    choices = config.get(CHOICES)
    kept = choices if isinstance(choices, dict) else {}
    return {**config, CHOICES: {**kept, str(note_type): choice._asdict()}}
