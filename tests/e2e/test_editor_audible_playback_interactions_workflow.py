"""What is heard when a repeat is interrupted (F-PLY-01, F-PLY-04).

Ported from the original's e2e/test_editor_audible_playback_interactions_workflow.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.audible_capture import AUDIBLE_SOURCE_NAME, finish_audible_capture
from tests.e2e.audible_scenarios import (
    BUSY_MAC,
    SELECTION_PLAY,
    WATCH_OUR_SHARE,
    audible_editor,
    audio_probe_js,
    expect_heard,
    our_share_ms,
    segment,
    silence,
    stood_still_ms,
    wait_for_audio,
    watch_for_a_stall,
)
from tests.e2e.cursor_helpers import pointer_js
from tests.e2e.editor_helpers import button_selector, wait_for_generated_file
from tests.e2e.helpers import click_selector, run_js, wait_for_js
from tests.e2e.playback_helpers import set_repeat, stop_audio, trusted_click

pytestmark = [pytest.mark.shared_desktop]


def test_audible_replacing_selection_during_repeat_cancels_the_old_region(anki_mw) -> None:
    """Neither a pass nor a timer of the old selection survives its replacement."""
    with audible_editor(
        anki_mw, AUDIBLE_SOURCE_NAME, capture_ms=4500, selection=(0.2, 0.3), repeat=True, repeat_pause_seconds=0.15
    ) as (editor, _note):
        # The page drags by itself: from here it came too late on a busy Mac, in the old selection's next pass. The old
        # sound has to end where it was let go.
        drag = "; ".join(f"__step('{step[0]}'); " + pointer_js(*step, shift=True).strip() for step in (("down", 0.6), ("move", 0.8), ("up", 0.8))) + "; __step('dragged')"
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
        trusted_click(editor, SELECTION_PLAY)
        # A slow Mac needs a second to untick Repeat: this pass must not be over by then.
        wait_for_audio(editor, lambda value: value["playCalls"] == 2 and 6000 <= value["currentTimeMs"] < 7000)
        dropped = round(wait_for_js(editor.web, "__dropped")["currentTimeMs"])
        print(f"the drag ended at {dropped} ms")
        assert 2500 <= dropped < 2950  # still in the old selection
        ours = our_share_ms(editor)
        set_repeat(editor, False)
        wait_for_audio(editor, lambda value: value["playCalls"] == 2 and value["state"]["state"] == "stopped")
        expect_heard(
            finish_audible_capture(editor),
            # The old pass stops as the drag begins, and the browser has to load the new selection's copy (C59). On
            # GitHub's Intel Macs that takes 40 to 100 ms, now and then hundreds.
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
        assert ours < 0  # shows all steps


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
    late = 1500 if BUSY_MAC else 350
    with audible_editor(
        anki_mw, AUDIBLE_SOURCE_NAME, capture_ms=5000, selection=(0.2, 0.3), repeat=True, repeat_pause_seconds=0.15
    ) as (editor, note):
        trusted_click(editor, SELECTION_PLAY)
        wait_for_audio(editor, lambda value: value["currentTimeMs"] >= 2400)
        click_selector(editor.web, button_selector("volume-down"), timeout=5.0)
        generated = wait_for_generated_file(note, Path(anki_mw.col.media.dir()), AUDIBLE_SOURCE_NAME)
        wait_for_audio(
            editor,
            lambda value: (
                value["state"]["src"] == generated
                and value["state"]["state"] == "playing"
                and value["currentTimeMs"] >= 350
            ),
            timeout=12.0,
        )
        set_repeat(editor, False)
        stop_audio(editor)
        expect_heard(
            finish_audible_capture(editor),
            [
                segment(2000, 2400, 80, 700, minDurationMs=250, maxDurationMs=1100),
                silence(0, 3500),  # the original's edits took 100 ms or more; these a few tens (P3), or less than 10
                # GitHub's Mac presses Stop late now and then: 1450 ms were heard, all of them right.
                segment(0, 500, 90, late, minDurationMs=250, maxDurationMs=850 + late),
            ],
            oracle={"transitionMaxMs": 40},
            durationToleranceMs=190,
            maxTransitionMs=250,
            sourcePositionToleranceMs=80,
        )
