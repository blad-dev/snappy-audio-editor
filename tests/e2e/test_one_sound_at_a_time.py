"""Only one sound at a time, whichever window it comes from: the newest wins (SPEC C63)."""

from __future__ import annotations

import pytest
from anki.sound import SoundOrVideoTag
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import select_one
from tests.e2e.editor_helpers import button_selector, open_editor, wait_for_single_controls
from tests.e2e.helpers import wait_for_condition
from tests.e2e.playback_helpers import trusted_click, wait_for_playback
from tests.e2e.test_card_plays_as_it_opens import _notes, _playing, browse  # noqa: F401


def _click_play(editor) -> None:
    trusted_click(editor, button_selector("play"))


def _is(editor, wanted: str) -> None:
    wait_for_playback(editor, lambda state: state["state"] == wanted, timeout=5.0)


@pytest.fixture
def two_windows(anki_mw, browse):  # noqa: F811
    """The browser, which plays its card, and a window that edits another one."""
    shown, edited = _notes(anki_mw, "in_the_browser.mp3", "edited_beside.mp3")
    browser = browse([shown], playback_speed_percent=25)
    editor, parent = open_editor(anki_mw, edited)
    wait_for_single_controls(editor, "edited_beside.mp3")
    select_one(browser, shown.card_ids()[0])
    _playing(browser, "in_the_browser.mp3")
    yield browser.editor, editor
    editor.set_note(None)
    parent.close()


def test_the_window_that_started_earlier_stops(two_windows) -> None:
    browser, editor = two_windows
    _click_play(editor)
    _is(editor, "playing")
    _is(browser, "stopped")
    _click_play(browser)
    _is(browser, "playing")
    _is(editor, "stopped")
    QTest.qWait(400)
    _is(browser, "playing")  # the other's end does not reach it


class Player:
    """In place of Anki's own: says what it was told."""

    def __init__(self) -> None:
        self.playing = ""

    def rank_for_tag(self, _tag) -> int:
        return 1000

    def play(self, tag, on_done) -> None:
        self.playing, self.on_done = tag.filename, on_done

    def stop(self) -> None:
        self.playing = ""
        self.on_done()


@pytest.fixture
def ankis_player(monkeypatch):
    from aqt.sound import av_player

    player = Player()
    monkeypatch.setattr(av_player, "players", [player])
    yield player
    if player.playing:
        player.stop()


def test_a_sound_of_ankis_own_silences_the_editor(two_windows, ankis_player) -> None:
    from aqt.sound import av_player

    browser, _editor = two_windows
    av_player.play_tags([SoundOrVideoTag("of_the_card.mp3")])
    assert ankis_player.playing == "of_the_card.mp3"
    _is(browser, "stopped")
    assert ankis_player.playing == "of_the_card.mp3"


@pytest.mark.allow_native_playback(stops=True)
def test_the_editor_silences_ankis_own_sound_and_what_would_follow(two_windows, ankis_player) -> None:
    from aqt.sound import av_player

    browser, editor = two_windows
    av_player.play_tags([SoundOrVideoTag("of_the_card.mp3"), SoundOrVideoTag("the_next.mp3")])
    _is(browser, "stopped")
    _click_play(editor)
    _is(editor, "playing")
    wait_for_condition(lambda: not ankis_player.playing, timeout=5.0, message="Anki's sound goes on")
    assert av_player.queue_is_empty()
    _is(editor, "playing")
