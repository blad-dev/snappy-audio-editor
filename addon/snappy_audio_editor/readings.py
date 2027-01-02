"""The readings of a Japanese text's kanji, on their way into a field (C88). Pure: no Anki."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

ON = "transcribe_readings"  # the setting
JAPANESE = "ja"
_KANJI = "\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
# As Anki's own filters have it: the space says where the kanji begin, and nobody sees it.
# From the first kanji of a row only: to begin at each took seconds in a long row.
_BRACKETS = re.compile(rf" ?(?<![{_KANJI}ヶ])([{_KANJI}ヶ][{_KANJI}\u3040-\u30ff]*)\[([\u3040-\u30ff]+)\]")
_FILTERS = "furigana|kanji|kana"


def wanted(config: Mapping[str, Any], language: str) -> bool:
    return language == JAPANESE and config.get(ON) is not False


def bracketed(parts: Iterable[Mapping[str, Any]]) -> str:
    """As Anki writes readings: 私[わたし]は 猫[ねこ]. Each kanji needs a space before it, but at a line's beginning."""
    text = ""
    for part in parts:
        if reading := part.get("reading"):
            space = "" if not text or text.endswith("\n") else " "
            text += f"{space}{part['text']}[{reading}]"
        else:
            text += str(part["text"])
    return text


def as_ruby(html: str) -> str:
    """For a field that shows its content as it is: the browser sets the readings above the kanji."""
    return _BRACKETS.sub(r"<ruby>\1<rt>\2</rt></ruby>", html)


def shows_brackets(note_type: Mapping[str, Any], field: str) -> bool:
    """Whether a card of this type makes readings out of the field's brackets."""
    use = re.compile(rf"\{{\{{(?:[^{{}}]*:)?\s*(?:{_FILTERS}):(?:[^{{}}]*:)?\s*{re.escape(field)}\s*\}}\}}")
    return any(use.search(card.get(side, "")) for card in note_type["tmpls"] for side in ("qfmt", "afmt"))
