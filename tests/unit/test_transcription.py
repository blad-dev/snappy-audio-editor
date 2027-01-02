"""What was heard, on its way into a field."""

from __future__ import annotations

import random
import time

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
        ('<div><span style="color: red"> &nbsp;</span><br></div>', "a &lt;b&gt; &amp; c"),
        # No words, but the user's all the same: it was overwritten.
        *(
            (kept, f"{kept}<br>a &lt;b&gt; &amp; c")
            for kept in (
                '<iframe src="https://example.org"></iframe>',
                "<canvas></canvas>",
                "<hr>",
                '<video src="v.mp4">',
                '<a href="https://example.org"></a>',
                "<!-- mine -->",
                '<table><tr><td style="height: 9px"></td></tr></table><input>',
            )
        ),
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
        (
            'old<iframe src="a"></iframe><canvas id="b"></canvas>',
            'new<br><iframe src="a"></iframe> <canvas id="b"></canvas>',
        ),
        ('old<video src="v.mp4">', 'new<br><video src="v.mp4">'),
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


def _long(signs: str, count: int, wrong: str, *, every: int = 25) -> tuple[str, str]:
    chosen = random.Random(5)
    card = "".join(chosen.choice(signs) for _ in range(count))
    return card, "".join(wrong if at % every == 0 else sign for at, sign in enumerate(card))


THAI = "กขคงจชซดตถทนบปผพฟมยรลวสหอะาเแโไ"
HAN = "的一是不了人我在有他" * 80 + "".join(chr(0x4E00 + n) for n in range(2000))


@pytest.mark.parametrize(
    ("signs", "wrong"), [(THAI, "ๆ"), ("あいうえおかきくけこさしすせそたちつてとなにぬねのはひふ", "ん"), (HAN, "错")]
)
@pytest.mark.parametrize("count", [900, 3_000, 10_000])
def test_a_long_text_is_compared_as_well_as_a_short_one_and_soon(signs: str, wrong: str, count: int) -> None:
    """It is done on the thread that draws the window: 40 minutes of Chinese took half a minute."""
    card, heard = _long(signs, count, wrong)
    begun = time.process_time()
    found = compare(card, heard)
    assert time.process_time() - begun < 0.8
    assert found is not None and 95 <= found.percent <= 97
    assert "".join(part.text for part in found.parts if part.only != "heard") == card
    assert "".join(part.text for part in found.parts if part.only != "field") == heard


def test_two_long_texts_that_have_nothing_in_common_are_compared_soon() -> None:
    begun = time.process_time()
    found = compare(_long(THAI, 10_000, "ๆ")[0], _long(THAI[::-1], 9_000, "ๆ")[1][::-1])
    assert found is not None and found.percent < 60
    assert time.process_time() - begun < 1.5


def test_a_missing_paragraph_does_not_spoil_what_follows() -> None:
    card, heard = _long(THAI, 4_000, "ๆ")
    found = compare(card, heard[:1_000] + heard[2_200:])
    assert found is not None and 66 <= found.percent <= 68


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
