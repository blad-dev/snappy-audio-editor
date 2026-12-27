"""What is heard of a selection is what the finished file holds, to the sample (the owner's rule for cuts).

The sound is what the page's <audio> really sends out. A lossless file has to hold the very same samples; an encoder
changes each of them a little, so an MP3, Ogg or Opus file is held to where its sound begins and ends.
"""

from __future__ import annotations

import re
import shutil
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.e2e.audible_capture import enable_audible_worklet
from tests.e2e.audible_scenarios import SELECTION_PLAY
from tests.e2e.cursor_helpers import SPEECH, ffmpeg_convert, open_real_graph_editor, shift_drag, wait_for_graph
from tests.e2e.editor_helpers import button_selector, wait_for_generated_file
from tests.e2e.exact_sound import PER_MS, QUIET, decoded, passes, place, recorded, same
from tests.e2e.graph_helpers import wait_for_track
from tests.e2e.helpers import run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import set_repeat, stop_audio, trusted_click, wait_for_playback

# Every kind of file Anki's page can play. The Ogg is the recording itself: all of its sound is on one Ogg page, as in
# most short clips. The others are made of it.
CLIPS = {
    "clip.wav": ("-ac", "1", "-ar", "48000"),
    "clip.flac": ("-ac", "1", "-ar", "48000"),
    "clip.mp3": ("-ac", "1", "-ar", "48000", "-b:a", "128k"),
    "plain.mp3": ("-ac", "1", "-ar", "24000", "-b:a", "48k", "-write_xing", "0"),  # as from text-to-speech services
    "clip.ogg": None,
    "made.ogg": ("-ac", "1", "-ar", "48000", "-c:a", "libvorbis"),  # as FFmpeg writes them, of several Ogg pages
    "clip.opus": ("-ac", "1", "-b:a", "96k"),
    "clip.webm": ("-ac", "1", "-c:a", "libopus", "-b:a", "96k"),
}
LOSSLESS = ("clip.wav", "clip.flac")
START, WORD, SHORT, SOFT, END = (0.0, 0.3), (0.2, 0.4), (0.55, 0.58), (0.05, 0.12), (0.7, 1.0)

every_clip = pytest.mark.parametrize("clip", CLIPS)


@contextmanager
def clip_editor(anki_mw, clip: str, **config: object):
    enable_audible_worklet(anki_mw)
    source = Path(anki_mw.col.media.dir()) / f"exact_{clip}"
    options = CLIPS[clip]
    if options is None:
        shutil.copy2(SPEECH, source)
    else:
        ffmpeg_convert(SPEECH, source, *options)
    editor, parent, _track = open_real_graph_editor(anki_mw, source, **config)
    try:
        yield editor, source
    finally:
        stop_audio(editor)
        editor.set_note(None)
        parent.close()


def select(editor, part: tuple[float, float]) -> tuple[int, int]:
    """The part of the clip that is selected now, in ms."""
    shift_drag(editor, *part)
    state = wait_for_graph(editor, lambda now: now["selection"] is not None)
    return state["selection"]["startMs"], state["selection"]["endMs"]


def stopped(editor):
    return lambda: wait_for_playback(editor, lambda state: state["state"] == "stopped")


def hear(editor, selector: str) -> list[float]:
    return recorded(editor, lambda: trusted_click(editor, selector), stopped(editor), 4000)


def cut(editor, command: str, before: str) -> str:
    """The file that ``command`` puts in the place of ``before``, shown and silent."""
    trusted_click(editor, button_selector(command))
    made = wait_for_generated_file(editor.note, Path(editor.mw.col.media.dir()), before)
    wait_for_track(editor, lambda state: state["sourceFilename"] == made)
    stopped(editor)()
    return made


def piece(sound: list[float], start: int, end: int, duration: int) -> list[float]:
    return sound[start * PER_MS : end * PER_MS if end < duration else None]


def encoded(made: list[float], wanted: list[float]) -> bool:
    """``made`` begins and ends where ``wanted`` does, but for one sample: at 44.1 kHz a ms is no whole number."""
    start, end = place(made, wanted)
    print(f"starts {start} and ends {end} samples off")
    return abs(start) <= 1 and abs(end) <= 1


@every_clip
def test_a_selection_is_heard_exactly_to_its_borders(anki_mw, clip) -> None:
    with clip_editor(anki_mw, clip) as (editor, source):
        sound = decoded(editor, source.name)
        duration = wait_for_track(editor)["durationMs"]
        wrong = {}
        for part in (WORD, SHORT, SOFT, START, END):
            start, end = select(editor, part)
            heard = hear(editor, SELECTION_PLAY)
            wrong[start, end] = same(heard, piece(sound, start, end, duration))
        assert not any(wrong.values()), wrong


@every_clip
@pytest.mark.parametrize("part", [WORD, START, END], ids=["middle", "start", "end"])
def test_the_file_that_keeps_a_selection_sounds_as_the_selection_did(anki_mw, clip, part) -> None:
    with clip_editor(anki_mw, clip) as (editor, source):
        sound = decoded(editor, source.name)
        duration = wait_for_track(editor)["durationMs"]
        wanted = piece(sound, *select(editor, part), duration)
        assert same(hear(editor, SELECTION_PLAY), wanted) == ""
        made = decoded(editor, cut(editor, "delete-rest", source.name))
        # This whole file is played as it is. At 24 kHz the page does so with another resampler than the one that
        # decodes it, which rings a little at a border in a loud place.
        assert same(hear(editor, button_selector("play")), made, 0.015 if clip == "plain.mp3" else QUIET) == ""
        if clip in LOSSLESS:
            assert same(made, wanted) == ""
        else:
            assert encoded(made, wanted)


@every_clip
def test_copying_and_deleting_a_selection_use_the_borders_that_were_heard(anki_mw, clip) -> None:
    with clip_editor(anki_mw, clip) as (editor, source):
        sound = decoded(editor, source.name)
        start, end = select(editor, WORD)
        trusted_click(editor, button_selector("copy-selection"))
        names = lambda: re.findall(r"\[sound:([^\]]+)\]", editor.note.fields[0])  # noqa: E731
        wait_for_condition(lambda: len(names()) == 2, timeout=10.0, message="no copy")
        word = decoded(editor, names()[1])
        rest = decoded(editor, cut(editor, "delete-selection", source.name))
        wanted_rest = sound[: start * PER_MS] + sound[end * PER_MS :]
        for made, wanted in ((word, sound[start * PER_MS : end * PER_MS]), (rest, wanted_rest)):
            if clip in LOSSLESS:
                assert same(made, wanted) == ""
            else:
                assert encoded(made, wanted)


@pytest.mark.parametrize("clip", ["clip.mp3", "clip.ogg"])
def test_each_pass_of_a_repeated_selection_is_heard_exactly(anki_mw, clip) -> None:
    with clip_editor(anki_mw, clip) as (editor, source):
        sound = decoded(editor, source.name)
        start, end = select(editor, SHORT)
        set_repeat(editor, True)
        frames = "window.__saeAudibleCapture.status().totalFrames"
        wait = lambda: wait_for_js_condition(editor.web, frames, lambda now: now >= 550 * PER_MS)  # noqa: E731
        heard = recorded(editor, lambda: trusted_click(editor, SELECTION_PLAY), wait, 700)
        heard_passes = passes(heard, piece(sound, start, end, end + 1))
        assert len(heard_passes) >= 3
        assert not any(heard_passes), heard_passes


@pytest.mark.parametrize("percent", [50, 75, 150])
def test_at_another_speed_a_selection_sounds_as_its_file_does(anki_mw, percent) -> None:
    with clip_editor(anki_mw, "clip.wav", playback_speed_percent=percent) as (editor, source):
        select(editor, WORD)
        before = hear(editor, SELECTION_PLAY)
        cut(editor, "delete-rest", source.name)
        assert same(hear(editor, button_selector("play")), before) == ""


@pytest.mark.parametrize("clip", ["clip.mp3", "clip.wav"])  # an Ogg clip has its copy with the graph
def test_play_pause_play_before_the_copy_is_made_plays_the_selection(anki_mw, clip) -> None:
    """On a slow computer: the copy a part plays from takes a while."""
    with clip_editor(anki_mw, clip) as (editor, source):
        sound = decoded(editor, source.name)
        duration = wait_for_track(editor)["durationMs"]
        late = "async (...args) => { await new Promise((then) => setTimeout(then, 1500)); return get(...args); }"
        run_js(editor.web, f"{{ const get = window.fetch; window.fetch = {late}; }}")
        start, end = select(editor, WORD)

        def play() -> None:
            trusted_click(editor, SELECTION_PLAY)
            wait_for_playback(editor, lambda state: state["state"] == "playing")
            trusted_click(editor, SELECTION_PLAY)
            wait_for_playback(editor, lambda state: state["state"] == "paused")
            trusted_click(editor, SELECTION_PLAY)

        assert same(recorded(editor, play, stopped(editor), 5000), piece(sound, start, end, duration)) == ""
