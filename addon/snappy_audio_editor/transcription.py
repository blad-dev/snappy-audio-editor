"""What was heard, on its way into a field. Pure: no Anki."""

from __future__ import annotations

import html
import re
import unicodedata
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Mapping
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

from .readings import as_ruby

if TYPE_CHECKING:
    from .contracts import SpeechSettings

CHOICES = "transcribe_choices"
ALWAYS_ADD = "transcribe_always_adds"
MINE = "transcribe_languages"
# In place of a language: find out which of the user's own is spoken.
AUTO = "auto"
# In place of a field's name. No field can be called that: Anki allows no colon in one.
CLIPBOARD = ":clipboard"

_QUOTED = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
# What a field can hold besides text, and what must outlive a new text.
_MEDIA = re.compile(
    rf"\[sound:[^\]]*\]|<(video|audio|object|svg|picture|iframe|canvas)\b{_QUOTED}>(?:.*?</\1\s*>)?"
    rf"|<(?:img|embed)\b{_QUOTED}>",
    re.IGNORECASE | re.DOTALL,
)
_TAG = re.compile(rf"</?[a-z]{_QUOTED}>|<!--.*?-->", re.IGNORECASE | re.DOTALL)
# What an editor leaves in a field whose words were deleted. All else is the user's, also where nothing is to be read.
_BLANK = re.compile(rf"(?:\s|&nbsp;|</?(?:br|div|p|span|font|b|i|u|em|strong)\b{_QUOTED}>)*", re.IGNORECASE)
_LINE_ENDS = re.compile(r"(?:<br\s*/?>|</(?:div|p|ul|ol|li|table|blockquote|h[1-6]|pre)\s*>)\s*$", re.IGNORECASE)

# Comparing a card's text with what was heard: readings, hints and the signs of a cloze are not said.
_READING = re.compile(r"<(rt|rp)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
_BLOCK = re.compile(r"<br\b|</?(?:div|p|ul|ol|li|td|tr|blockquote|h[1-6]|pre)\b", re.IGNORECASE)
_CLOZE = re.compile(r"\{\{c[\d,]+::(.*?)(?:::[^{}]*)?\}\}", re.DOTALL)
_TTS = re.compile(r"\[/?anki:[^\]]*\]")
_HAN = "\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
# From the first kanji of a row only: to begin at each took 1.3 s in 10,000 characters of Chinese.
_FURIGANA = re.compile(rf" ?(?<![{_HAN}])([{_HAN}]+[\u3040-\u30ff]*)\[[^\]]*\]")
# Written without spaces: there, each character counts as a word. Kana, Han, Thai, Lao, Burmese, Khmer.
_UNIT = re.compile(
    rf"[\u3040-\u30ff{_HAN}\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]"
    rf"|[^\s\u3040-\u30ff{_HAN}\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]+"
)
# Signs that help a learner and that no model writes: stress, and the vowels of Arabic and Hebrew.
_AIDS = re.compile("[\u0300-\u036f\u0591-\u05c7\u064b-\u0652\u0670]")


# Comparing takes longer with the square of the length: a long text is compared piece by piece. In words, or in
# characters where a language writes no spaces.
PIECE = 300
# So many in a row that are the same, and nowhere else in either text, are the same place.
ROW = 6
# Two pieces without one: they have little in common, and need not be compared exactly.
FAR = 2_000_000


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


def with_text(field_html: str, text: str, how: str, *, ruby: bool = False) -> str:
    """``field_html`` with ``text`` at its end, or in the place of its words (``how``: "add" or "replace"). ``ruby``:
    the readings in brackets go above their kanji."""
    new = "<br>".join(html.escape(line, quote=False) for line in text.splitlines())
    if ruby:
        new = as_ruby(new)
    if how == "replace":
        media = [found.group() for found in _MEDIA.finditer(field_html)]
        return f"{new}<br>{' '.join(media)}" if media else new
    if _BLANK.fullmatch(field_html):
        return new
    return f"{field_html}{'' if _LINE_ENDS.search(field_html) else '<br>'}{new}"


def remembered(config: Mapping[str, Any], note_type: int | str) -> Choice | None:
    choices = config.get(CHOICES)
    one = choices.get(str(note_type)) if isinstance(choices, dict) else None
    if not isinstance(one, dict) or not isinstance(one.get("language"), str) or not isinstance(one.get("to"), str):
        return None
    return Choice(one["language"], one["to"])


def languages_chosen(config: Mapping[str, Any]) -> set[str]:
    """The languages of all note types that have a choice."""
    choices = config.get(CHOICES)
    found = [remembered(config, kind) for kind in choices] if isinstance(choices, dict) else []
    return {choice.language for choice in found if choice is not None and choice.language != AUTO}


def my_languages(config: Mapping[str, Any], known: Iterable[str]) -> list[str]:
    """The user's own, as Settings have them, or else those Transcribe has been used with."""
    chosen = config.get(MINE)
    named = [code for code in chosen if isinstance(code, str)] if isinstance(chosen, list) else []
    there = set(known)
    mine = [code for code in dict.fromkeys(named) if code in there]
    return mine or sorted(languages_chosen(config) & there)


def with_choice(config: Mapping[str, Any], note_type: int, choice: Choice) -> dict[str, Any]:
    """``config`` in which the note type has ``choice``."""
    choices = config.get(CHOICES)
    kept = choices if isinstance(choices, dict) else {}
    return {**config, CHOICES: {**kept, str(note_type): choice._asdict()}}


class Part(NamedTuple):
    """A piece of a comparison; ``only``: "field" or "heard" if the other has something else there, "" if both agree."""

    text: str
    only: Literal["", "field", "heard"]


class Comparison(NamedTuple):
    percent: int
    parts: list[Part]


def _card_text(field_html: str) -> str:
    """The words of a field as somebody would say them."""
    text = _BLOCK.sub(r" \g<0>", _MEDIA.sub(" ", _READING.sub("", field_html)))
    text = html.unescape(_TAG.sub("", text)).replace("\xa0", " ")
    text = _FURIGANA.sub(r"\1", _TTS.sub(" ", _CLOZE.sub(r"\1", text)))
    return " ".join(text.split())


def _units(text: str) -> tuple[list[int], list[str]]:
    """Where each word begins, and the words without what nobody hears: capitals, punctuation, signs for learners."""
    starts, keys = [], []
    for found in _UNIT.finditer(text):
        plain = _AIDS.sub("", unicodedata.normalize("NFKC", found.group())).casefold().replace("ё", "е")
        if key := "".join(sign for sign in plain if unicodedata.category(sign)[0] in "LMN"):
            starts.append(found.start())
            keys.append(key)
    return [*starts, len(text)], keys


def can_choose(offered: SpeechSettings, language: object) -> bool:
    return language in offered["languages"] or (language == AUTO and len(offered["mine"]) > 1)


def _only_once(keys: list[str]) -> dict[tuple[str, ...], int]:
    """Where each row of words begins that is there just once."""
    places: dict[tuple[str, ...], int] = {}
    for at, row in enumerate(zip(*(keys[start:] for start in range(ROW)), strict=False)):
        places[row] = -1 if row in places else at
    return {row: at for row, at in places.items() if at >= 0}


def _same_places(one: list[str], other: list[str]) -> list[tuple[int, int]]:
    """Places in both texts that are surely the same, in the order of both."""
    there = _only_once(other)
    ends: list[int] = []  # the longest rising row of them: for each length, where it ends at the soonest
    chain: list[tuple[int, int, int]] = []
    last: list[int] = []
    for row, at in _only_once(one).items():
        if (to := there.get(row)) is None:
            continue
        length = bisect_left(ends, to)
        chain.append((at, to, last[length - 1] if length else -1))
        ends[length : length + 1] = [to]
        last[length : length + 1] = [len(chain) - 1]
    found, link = [], last[-1] if last else -1
    while link >= 0:
        at, to, link = chain[link]
        found.append((at, to))
    return found[::-1]


def _differences(one: list[str], other: list[str]) -> Iterator[tuple[str, int, int, int, int]]:
    """As SequenceMatcher.get_opcodes()."""
    cuts, before = [], (0, 0)
    for at, to in _same_places(one, other) if min(len(one), len(other)) > PIECE else []:
        if min(at - before[0], to - before[1]) >= PIECE:
            before = (at, to)
            cuts.append(before)
    begun, heard = 0, 0
    for end, heard_end in [*cuts, (len(one), len(other))]:
        here, there = one[begun:end], other[heard:heard_end]
        matcher = SequenceMatcher(None, here, there, autojunk=len(here) * len(there) > FAR)
        for what, a, b, c, d in matcher.get_opcodes():
            yield what, begun + a, begun + b, heard + c, heard + d
        begun, heard = end, heard_end


def compare(field_html: str, heard: str) -> Comparison | None:
    """How much of a field's words was heard, and where the two differ; None if the field has no words."""
    card = _card_text(field_html)
    (card_at, card_keys), (heard_at, heard_keys) = _units(card), _units(heard)
    if not card_keys:
        return None
    card_at[0] = heard_at[0] = 0  # a sign before the first word belongs to it
    same, total, parts = 0, 0, []
    for what, a, b, c, d in _differences(card_keys, heard_keys):
        # "weiter gehen" and "weitergehen" sound the same
        if what == "equal" or "".join(card_keys[a:b]) == "".join(heard_keys[c:d]):
            same, total = same + b - a, total + b - a
            parts.append(Part(card[card_at[a] : card_at[b]], ""))
            continue
        total += max(b - a, d - c)
        parts += [Part(card[card_at[a] : card_at[b]], "field")] if b > a else []
        parts += [Part(heard[heard_at[c] : heard_at[d]], "heard")] if d > c else []
    return Comparison(100 * same // total, parts)
