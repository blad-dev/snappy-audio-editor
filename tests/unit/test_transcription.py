"""What was heard, on its way into a field."""

from __future__ import annotations

import pytest

from addon.snappy_audio_editor.transcription import (
    CLIPBOARD,
    Choice,
    has_text,
    remembered,
    spoken,
    with_choice,
    with_text,
)


def word(text: str, *, joined: bool = False) -> dict[str, object]:
    return {"text": text, "start_ms": 0, "end_ms": 1, **({"joined": True} if joined else {})}


@pytest.mark.parametrize(
    ("words", "text"),
    [
        ([], ""),
        ([word("Guten"), word("Tag.")], "Guten Tag."),
        ([word("今日"), word("は", joined=True), word("晴れ", joined=True)], "今日は晴れ"),
        ([word(" a "), word(""), word("b")], "a b"),
    ],
)
def test_the_words_become_one_text(words: list[dict[str, object]], text: str) -> None:
    assert spoken(words) == text


@pytest.mark.parametrize(
    ("field", "answer"),
    [
        ("", False),
        ("<br>", False),
        ("<div>&nbsp;</div>", False),
        ("[sound:a.mp3]", False),
        ('<img src="a.png"> [sound:a.mp3]', False),
        ("Tag", True),
        ("<b>Tag</b> [sound:a.mp3]", True),
        ("1 < 2", True),
        (r"\(x\)", True),
    ],
)
def test_a_field_with_only_media_has_no_text(field: str, answer: bool) -> None:
    assert has_text(field) is answer


@pytest.mark.parametrize(
    ("field", "added"),
    [
        ("", "a &lt;b&gt; &amp; c"),
        ("<br>", "a &lt;b&gt; &amp; c"),
        ("Tag", "Tag<br>a &lt;b&gt; &amp; c"),
        ("[sound:a.mp3]", "[sound:a.mp3]<br>a &lt;b&gt; &amp; c"),
        ("<div>Tag</div>", "<div>Tag</div>a &lt;b&gt; &amp; c"),  # a block ends its line itself
    ],
)
def test_text_goes_to_the_end_of_a_field(field: str, added: str) -> None:
    assert with_text(field, "a <b> & c", "add") == added


def test_lines_stay_lines() -> None:
    assert with_text("", "one\r\ntwo\nthree", "add") == "one<br>two<br>three"


@pytest.mark.parametrize(
    ("field", "replaced"),
    [
        ("old <b>text</b>", "new"),
        ("old [sound:a &amp; b.mp3] text [sound:c.ogg]", "new<br>[sound:a &amp; b.mp3] [sound:c.ogg]"),
        (
            'old<img src="a>b.png">text<video src="v.mp4"></video>',
            'new<br><img src="a>b.png"> <video src="v.mp4"></video>',
        ),
        ("[anki:tts lang=de_DE]old[/anki:tts]", "new"),
    ],
)
def test_replacing_a_text_keeps_every_sound_and_picture(field: str, replaced: str) -> None:
    assert with_text(field, "new", "replace") == replaced


def test_each_note_type_keeps_its_choice() -> None:
    config: dict[str, object] = {"transcribe_choices": {"7": {"language": "de", "to": "Back"}}}
    assert remembered(config, 7) == Choice("de", "Back")
    assert remembered(config, 8) is None
    changed = with_choice(config, 8, Choice("ja", CLIPBOARD))
    assert remembered(changed, 8) == Choice("ja", CLIPBOARD)
    assert remembered(changed, 7) == Choice("de", "Back")
    assert config == {"transcribe_choices": {"7": {"language": "de", "to": "Back"}}}


@pytest.mark.parametrize("wrong", [None, [], {"7": 3}, {"7": {"language": 1, "to": "x"}}, {"7": {"language": "de"}}])
def test_a_choice_spoiled_by_hand_counts_as_none(wrong: object) -> None:
    assert remembered({"transcribe_choices": wrong}, 7) is None
    assert remembered(with_choice({"transcribe_choices": wrong}, 7, Choice("de", "Back")), 7) == Choice("de", "Back")
