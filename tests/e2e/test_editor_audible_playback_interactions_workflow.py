"""What is heard when a repeat is interrupted (F-PLY-01, F-PLY-04).

Ported from the original's e2e/test_editor_audible_playback_interactions_workflow.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.audible_capture import AUDIBLE_SOURCE_NAME, finish_audible_capture
from tests.e2e.audible_scenarios import (
    PRESS_PLAY,
    SELECTION_PLAY,
    UNTICK_REPEAT,
    WATCH_OUR_SHARE,
    audible_editor,
    audio_probe_js,
    expect_heard,
    our_share_ms,
    page_does,
    segment,
    silence,
    stood_still_ms,
    wait_for_audio,
    watch_for_a_stall,
)
from tests.e2e.cursor_helpers import pointer_js
from tests.e2e.editor_helpers import button_selector, wait_for_generated_file
from tests.e2e.helpers import click_selector, run_js, wait_for_js
from tests.e2e.playback_helpers import trusted_click, wait_for_playback

pytestmark = [pytest.mark.shared_desktop]


def _selecting(start: float, end: float) -> str:
    """The page drags a selection by itself."""
    return "; ".join(pointer_js(*step, shift=True).strip() for step in (("down", start), ("move", end), ("up", end)))


def test_audible_replacing_selection_during_repeat_cancels_the_old_region(anki_mw) -> None:
    """Neither a pass nor a timer of the old selection survives its replacement."""
    with audible_editor(
        anki_mw, AUDIBLE_SOURCE_NAME, capture_ms=4500, selection=(0.2, 0.3), repeat=True, repeat_pause_seconds=0.15
    ) as (editor, _note):
        # The page drags by itself: from here it came too late on a busy Mac, in the old selection's next pass. The old
        # sound has to end where it was let go.
        drag = _selecting(0.6, 0.8)
        run_js(
            editor.web,
            f"""
            const timer = setInterval(() => {{
              if (!(window.__snappyTest.audio(0)?.currentTime >= 2.5)) return;
              clearInterval(timer);
              window.__dropped = {audio_probe_js()};
              {WATCH_OUR_SHARE}
              {drag};
            }}, 10);
            """,
        )
        page_does(editor, "__saeAudioProbe.playCalls === 2 && audio().currentTime >= 6.1", UNTICK_REPEAT)
        trusted_click(editor, SELECTION_PLAY)
        wait_for_audio(editor, lambda value: value["playCalls"] == 2 and value["state"]["state"] == "stopped")
        assert wait_for_playback(editor, lambda state: not state["repeat"])
        dropped = round(wait_for_js(editor.web, "__dropped")["currentTimeMs"])
        print(f"the drag ended at {dropped} ms")
        assert 2500 <= dropped < 2950  # still in the old selection
        ours = our_share_ms(editor)
        expect_heard(
            finish_audible_capture(editor),
            # The old pass stops as the drag begins, and the browser has to load the new selection's copy (C59). On
            # GitHub's Intel Macs that takes 40 to 150 ms, now and then hundreds.
            [
                segment(2000, dropped, 80, 130),
                silence(0, 1000),
                segment(6000, 8000, 90, 130),
            ],
            durationToleranceMs=190,
            maxTransitionMs=250,
            sourcePositionToleranceMs=80,
        )
        # The owner's choice of 2027-01-01: a tight limit for the add-on's own part, on every system. It takes 3 ms.
        # Those Macs also stand still for 20 to 360 ms in one of five runs: what is ours takes its time again each time,
        # a halt does not.
        if ours > 20:
            trusted_click(editor, SELECTION_PLAY)
            wait_for_audio(editor, lambda value: value["playCalls"] == 3 and value["currentTimeMs"] >= 6050)
            again = []
            for part in ((0.1, 0.4), (0.5, 0.8), (0.1, 0.4), (0.5, 0.8)):
                run_js(editor.web, f"{{ {WATCH_OUR_SHARE}; {_selecting(*part)}; }}")
                again.append(our_share_ms(editor))
            ours = min(again)
        assert ours <= 20


def test_audible_selection_ends_where_it_should_in_a_hidden_window(anki_mw) -> None:
    """No frames are drawn there, and the page hears of the clip's position only every 250 ms."""
    with audible_editor(anki_mw, AUDIBLE_SOURCE_NAME, capture_ms=3000, selection=(0.2, 0.26)) as (editor, _note):
        run_js(editor.web, "window.requestAnimationFrame = () => 1")
        watch_for_a_stall(editor)
        trusted_click(editor, SELECTION_PLAY)
        wait_for_audio(editor, lambda value: value["playCalls"] == 1 and value["state"]["state"] == "stopped")
        late = 80 + stood_still_ms(editor)
        expect_heard(
            finish_audible_capture(editor),
            [segment(2000, 2600, 80, late)],
            durationToleranceMs=late,
            maxTransitionMs=250,
        )


def test_audible_transform_during_repeat_stops_old_audio_and_autoplays_new_source(anki_mw) -> None:
    """An edit silences the old file at once, and the new file plays from its start."""
    with audible_editor(
        anki_mw, AUDIBLE_SOURCE_NAME, capture_ms=5000, selection=(0.2, 0.3), repeat=True, repeat_pause_seconds=0.15
    ) as (editor, note):
        new_one = f"playback().state === 'playing' && playback().src !== {AUDIBLE_SOURCE_NAME!r}"
        page_does(editor, f"{new_one} && audio().currentTime >= 0.35", PRESS_PLAY)
        trusted_click(editor, SELECTION_PLAY)
        wait_for_audio(editor, lambda value: value["currentTimeMs"] >= 2400)
        click_selector(editor.web, button_selector("volume-down"), timeout=5.0)
        generated = wait_for_generated_file(note, Path(anki_mw.col.media.dir()), AUDIBLE_SOURCE_NAME)
        wait_for_audio(
            editor,
            lambda value: value["state"]["src"] == generated and value["state"]["state"] == "paused",
            timeout=12.0,
        )
        expect_heard(
            finish_audible_capture(editor),
            [
                segment(2000, 2400, 80, 700, minDurationMs=250, maxDurationMs=1100),
                silence(0, 3500),  # the original's edits took 100 ms or more; these a few tens (P3), or less than 10
                segment(0, 500, 90, 350, minDurationMs=250, maxDurationMs=1200),
            ],
            oracle={"transitionMaxMs": 40},
            durationToleranceMs=190,
            maxTransitionMs=250,
            sourcePositionToleranceMs=80,
        )
