"""The readings of Japanese kanji (C88)."""

from __future__ import annotations

import html
import io
import tarfile
import time
from pathlib import Path

import pytest
from snappy_audio_editor.engine_install import InstallError
from snappy_audio_editor.readings import as_ruby, bracketed, shows_brackets, wanted
from snappy_audio_editor.speech_models import unpack_dictionary
from snappy_audio_editor.transcription import compare, with_text

CAT = [{"text": "私", "reading": "わたし"}, {"text": "と English "}, {"text": "猫", "reading": "ねこ"}, {"text": "。"}]


def test_readings_stand_in_brackets_as_anki_has_them() -> None:
    assert bracketed(CAT) == "私[わたし]と English  猫[ねこ]。"
    assert bracketed([{"text": "あ\n"}, {"text": "猫", "reading": "ねこ"}]) == "あ\n猫[ねこ]"
    assert bracketed([{"text": "食べ物", "reading": "たべもの"}]) == "食べ物[たべもの]"


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        (bracketed(CAT), "<ruby>私<rt>わたし</rt></ruby>と English <ruby>猫<rt>ねこ</rt></ruby>。"),
        ("一ヶ月[いっかげつ]", "<ruby>一ヶ月<rt>いっかげつ</rt></ruby>"),
        ("猫[sound:x.mp3] a[b] 猫[1]", "猫[sound:x.mp3] a[b] 猫[1]"),
    ],
)
def test_without_ankis_filter_they_stand_above_the_kanji(text: str, shown: str) -> None:
    assert as_ruby(text) == shown


def test_ruby_is_the_only_html_in_a_text() -> None:
    written = with_text("x", "<b> 猫[ねこ]", "add", ruby=True)
    assert written == "x<br>&lt;b&gt;<ruby>猫<rt>ねこ</rt></ruby>"
    assert with_text("", "<b> 猫[ねこ]", "add") == "&lt;b&gt; 猫[ねこ]"
    for field in (written, html.escape("x ") + bracketed(CAT)):
        assert "ねこ" not in "".join(part.text for part in compare(field, "x")[1])  # type: ignore[index]


@pytest.mark.parametrize(
    ("template", "answer"),
    [
        ("{{furigana:Back}}", True),
        ("{{ kana:Back }}", True),
        ("{{type:kanji:Back}}", True),
        ("{{furigana:edit:Back}}", True),
        ("{{Back}} {{furigana:Front}}", False),
        ("{{furigana:Back 2}}", False),
        ("furigana:Back", False),
    ],
)
def test_the_note_types_cards_say_whether_they_read_brackets(template: str, answer: bool) -> None:
    for side in ("qfmt", "afmt"):
        assert shows_brackets({"tmpls": [{"qfmt": "", "afmt": ""}, {side: template}]}, "Back") is answer


def test_only_japanese_has_them_unless_they_are_switched_off() -> None:
    assert wanted({}, "ja") and wanted({"transcribe_readings": True}, "ja")
    assert not wanted({}, "zh-Hans") and not wanted({}, "ja-Hira") and not wanted({"transcribe_readings": False}, "ja")


def _archive(path: Path, name: str) -> Path:
    with tarfile.open(path, "w:xz") as packed:
        told = tarfile.TarInfo(name)
        told.size = 5
        packed.addfile(told, io.BytesIO(b"words"))
    return path


def test_the_dictionary_is_unpacked_once(tmp_path: Path) -> None:
    archive = _archive(tmp_path / "ipadic-mecab-2_7_0.tar.xz", "ipadic-mecab-2_7_0/system.dic.zst")
    file = unpack_dictionary(archive)
    assert file.read_bytes() == b"words" and file.parent == tmp_path
    archive.unlink()
    assert unpack_dictionary(archive) == file


@pytest.mark.parametrize("what", ["another", "cut", "none"])
def test_an_archive_that_is_none_is_damaged(tmp_path: Path, what: str) -> None:
    archive = _archive(tmp_path / "x.tar.xz", "other")
    if what != "another":
        archive.write_bytes(archive.read_bytes()[:60] if what == "cut" else b"none")
    with pytest.raises(InstallError, match="damaged"):
        unpack_dictionary(archive)
    assert [path.name for path in tmp_path.iterdir()] == ["x.tar.xz"]


def test_a_long_row_of_kanji_does_not_hold_up_the_editor() -> None:
    row = "漢" * 1_500
    begun = time.process_time()
    assert as_ruby(row) == row
    assert as_ruby(f"{row}[かん]") == f"<ruby>{row}<rt>かん</rt></ruby>"
    assert time.process_time() - begun < 0.3
