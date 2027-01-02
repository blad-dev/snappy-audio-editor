"""What was heard, on its way into a field."""

from __future__ import annotations

import pytest

from addon.snappy_audio_editor.transcription import (
    CLIPBOARD,
    Choice,
    can_choose,
    compare,
    has_text,
    languages_chosen,
    my_languages,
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


def _marked(field: str, heard: str) -> tuple[int, str]:
    found = compare(field, heard)
    assert found is not None
    signs = {"": "", "field": "-", "heard": "+"}
    return found.percent, "|".join(signs[part.only] + part.text.strip() for part in found.parts)


@pytest.mark.parametrize(
    ("field", "heard", "percent", "marked"),
    [
        ("Ein Vertrag ist da.", "Ein Vertrag ist da.", 100, "Ein Vertrag ist da."),
        ("<b>Ein</b> VERTRAG&nbsp;ist da", "ein Vertrag, ist da!", 100, "Ein VERTRAG ist da"),
        ("Ein Vertrag ist da.", "Ein Fertrag ist da.", 75, "Ein|-Vertrag|+Fertrag|ist da."),
        ("Ein Vertrag", "Ein neuer Vertrag", 66, "Ein|+neuer|Vertrag"),
        ("Ein neuer Vertrag", "Ein Vertrag", 66, "Ein|-neuer|Vertrag"),
        ("weiter gehen", "Weitergehen.", 100, "weiter gehen"),
        ("E-Mail – sofort", "Email sofort", 100, "E-Mail – sofort"),
        ("eins<br>zwei<div>drei</div>vier", "eins zwei drei vier", 100, "eins zwei drei vier"),
        ("Die {{c1::Stadt::place}} {{c2::schläft}}", "Die Stadt schläft", 100, "Die Stadt schläft"),
        ("Straße", "STRASSE", 100, "Straße"),
        ("за\u0301мок и ёлка", "Замок и елка.", 100, "за\u0301мок и ёлка"),
        ("كِتَاب", "كتاب", 100, "كِتَاب"),
        ("हिन्दी", "हिन्दु", 0, "-हिन्दी|+हिन्दु"),
        (" 食[た]べる", "食べる。", 100, "食べる"),
        ("<ruby>漢字<rp>(</rp><rt>かんじ</rt><rp>)</rp></ruby>です", "漢字です", 100, "漢字です"),
        ("私は行く", "私が行く", 75, "私|-は|+が|行く"),
        ("[anki:tts lang=de_DE]Hallo[/anki:tts] [sound:a.mp3]", "Hallo", 100, "Hallo"),
        ("Hallo", "", 0, "-Hallo"),
        ("Hallo", "...", 0, "-Hallo"),
    ],
)
def test_a_cards_text_is_compared_with_what_was_heard(field: str, heard: str, percent: int, marked: str) -> None:
    assert _marked(field, heard) == (percent, marked)


@pytest.mark.parametrize("field", ["", "<br>", "[sound:a.mp3]", '<img src="a.png"> –'])
def test_a_field_without_words_has_nothing_to_compare(field: str) -> None:
    assert compare(field, "Hallo") is None


def test_only_a_text_heard_whole_has_a_hundred_percent() -> None:
    found = compare("x " * 300 + "y", "x " * 300)
    assert found is not None and found.percent == 99


def test_the_languages_of_all_note_types() -> None:
    config: dict[str, object] = {"transcribe_choices": {"7": {"language": "de", "to": "Back"}, "8": 3}}
    assert languages_chosen(config) == {"de"}
    assert languages_chosen({}) == languages_chosen({"transcribe_choices": 3}) == set()


@pytest.mark.parametrize(
    ("config", "mine"),
    [
        ({"transcribe_languages": ["ja", "de", "ja", 3, "xx"]}, ["ja", "de"]),
        (
            {"transcribe_choices": {"7": {"language": "de", "to": "Back"}, "8": {"language": "auto", "to": "Back"}}},
            ["de"],
        ),
        ({"transcribe_languages": ["ja"], "transcribe_choices": {"7": {"language": "de", "to": "Back"}}}, ["ja"]),
        ({"transcribe_languages": "de"}, []),
        ({}, []),
    ],
)
def test_the_users_own_languages_are_the_chosen_or_the_used(config: dict[str, object], mine: list[str]) -> None:
    assert my_languages(config, ["de", "en", "ja"]) == mine


def test_finding_out_the_language_needs_two_to_choose_from() -> None:
    for mine, can in ([], False), (["de"], False), (["de", "ja"], True):
        offered = {"languages": ["de", "en", "ja"], "locale": "en", "mine": mine}
        assert can_choose(offered, "auto") is can  # type: ignore[arg-type]
        assert can_choose(offered, "en") is True  # type: ignore[arg-type]
        assert can_choose(offered, "xx") is can_choose(offered, None) is False  # type: ignore[arg-type]
