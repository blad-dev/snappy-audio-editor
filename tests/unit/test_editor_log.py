"""The editor's steps in the log: enough to see their order, and no word of a note (F-RUN-02)."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from addon.snappy_audio_editor import editor_log

NOTE = SimpleNamespace(id=1234)


@pytest.fixture
def texts(monkeypatch):
    said = SimpleNamespace(texts=False)
    monkeypatch.setattr(editor_log.runtime, "diagnostics", lambda: said)
    return said


@pytest.fixture
def lines(caplog, texts):
    caplog.set_level(logging.DEBUG, logger=editor_log.log.name)
    return lambda: [record.getMessage() for record in caplog.records]


def test_a_command_is_told_without_its_texts(lines) -> None:
    editor_log.command(
        {
            "cmd": "write-text",
            "note": "7",
            "ord": 0,
            "to": 1,
            "how": "add",
            "text": "My secret diary",
            "name": "Liebe Maria.mp3",
            "fields": ["first secret", ""],
            "new": {"deep": "hidden secret"},
        }
    )
    (line,) = lines()
    assert line == (
        'page: {"cmd": "write-text", "note": "7", "ord": 0, "to": 1, "how": "add", "text": "<15>", '
        '"name": "Liebe Maria.mp3", '
        '"fields": ["<12>", "<0>"], "new": {"deep": "<13>"}}'
    )


def test_so_is_what_ankis_page_says_to_anki(lines) -> None:
    for message in ("key:0", "key:1:1234:a secret: with\nlines", "focus:0", "saved", "play:secret", "saved secret"):
        editor_log.ankis(message)
    assert lines() == [
        "Anki's page: key:0",
        "Anki's page: key:1, note 1234, 20 letters",
        "Anki's page: focus:0",
        "Anki's page: saved",
    ]


def test_a_note_is_told_by_its_number_and_lengths(lines) -> None:
    editor_log.shows(NOTE, ["secret", ""])
    editor_log.writes(NOTE, ["secret!", ""], [0])
    editor_log.stored(NOTE, ["secret!", "x"])
    editor_log.stored(NOTE, None)
    assert lines() == [
        "note 1234 is shown, letters [6, 0]",
        "we write field [0] of note 1234, letters [7, 0]",
        "note 1234 has changed, letters [7, 1]",
        "note 1234 has changed, letters None",
    ]


def test_nothing_is_made_ready_without_debug_logging(caplog) -> None:
    caplog.set_level(logging.INFO, logger=editor_log.log.name)
    editor_log.command({"cmd": object()})  # JSON cannot say it
    assert not caplog.records


def test_a_tester_can_have_the_texts_too(lines, texts) -> None:
    texts.texts = True
    editor_log.command({"cmd": "write-text", "text": "ねこ"})
    editor_log.ankis("key:1:1234:my text")
    editor_log.shows(NOTE, ["my text"])
    assert lines() == [
        'page: {"cmd": "write-text", "text": "ねこ"}',
        "Anki's page: key:1:1234:my text",
        "note 1234 is shown, letters ['my text']",
    ]


@pytest.mark.parametrize(
    ("version", "wanted", "done"),
    [("1.0.0b6.dev1", True, True), ("1.0.0b6.dev1", False, False), ("1.0.0b6", True, False)],
)
def test_but_only_in_an_experimental_version(monkeypatch, version: str, wanted: bool, done: bool) -> None:
    monkeypatch.setattr(editor_log.runtime, "VERSION", version)
    assert editor_log.runtime._log_texts({"log_note_texts": wanted}) is done
