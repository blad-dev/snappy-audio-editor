"""Where a selection that has played starts again (SPEC C71): the end of a clip can be trimmed zoomed in."""

from __future__ import annotations

import pytest

from tests.e2e.cursor_helpers import (
    TOLERANCE_MS,
    drag_handle,
    open_real_graph_editor,
    plain_drag,
    played,
    real_clip,
    shift_drag,
    trace_audio,
    wait_for_graph,
    wraps,
)
from tests.e2e.helpers import run_js
from tests.e2e.playback_helpers import configure, set_repeat
from tests.e2e.test_editor_region_playback_workflow import _close, _first_heard, _play, _state, _wait_for_wraps


@pytest.fixture
def opened(anki_mw):
    """An editor on the clip with the way asked for, no Repeat, and 10 to 90 % of it selected."""
    windows = []

    def open_with(way: str, **config):
        configure(anki_mw, play_restarts_at=way, repeat_playback_by_default=False, **config)
        editor, parent, track = open_real_graph_editor(anki_mw, real_clip(anki_mw))
        windows.append((editor, parent))
        shift_drag(editor, 0.1, 0.9)
        return editor, track["durationMs"]

    yield open_with
    for editor, parent in windows:
        _close(editor, parent)


def _zoom(editor, start: float, end: float) -> dict:
    run_js(editor.web, f"window.__snappyTest.setViewport(0, {round(start)}, {round(end)})")
    return wait_for_graph(
        editor, lambda s: abs(s["viewportStartMs"] - start) <= 2 and abs(s["viewportEndMs"] - end) <= 2
    )


def _near(ms: float, wanted: float) -> bool:
    return abs(ms - wanted) <= 2 * TOLERANCE_MS


@pytest.mark.parametrize("way", ["cursor", "view", "selection", "border"])
def test_the_end_is_trimmed_zoomed_in(opened, way: str) -> None:
    """Zoomed to the last part, the user moves the end border and listens, again and again."""
    editor, d = opened(way)
    for end in (0.7, 0.6):  # of the plot, which shows the second half
        before = max(0.1 * d, (0.5 + end / 2) * d - 1500)
        wanted = {"cursor": 0.5 * d, "view": 0.5 * d, "selection": 0.1 * d, "border": before}[way]
        if end == 0.7 or way in ("selection", "border"):  # there the graph has followed the sound away
            _zoom(editor, 0.5 * d, d)
        drag_handle(editor, "end", 0.8 if end == 0.7 else 0.7, end)
        wait_for_graph(editor, lambda s, end=end: abs(s["selection"]["endMs"] - (0.5 + end / 2) * d) <= 0.02 * d)
        trace_audio(editor)
        _play(editor)
        _state(editor, "playing")
        assert _near(_first_heard(editor), wanted)
        _state(editor, "stopped")
        assert max(played(editor)) <= (0.5 + end / 2) * d + 3 * TOLERANCE_MS
        if way in ("cursor", "view"):  # the graph shows the same part again
            wait_for_graph(editor, lambda s: abs(s["viewportStartMs"] - 0.5 * d) <= 2)


def test_each_pass_starts_where_the_user_clicked(opened) -> None:
    editor, d = opened("cursor")
    set_repeat(editor, True)
    plain_drag(editor, 0.6, 0.6)
    trace_audio(editor)
    _play(editor)
    assert all(_near(restart, 0.6 * d) for restart in wraps(_wait_for_wraps(editor, 2)))


def test_the_next_play_starts_where_the_user_clicked(opened) -> None:
    editor, d = opened("cursor")
    plain_drag(editor, 0.6, 0.6)
    for _turn in range(2):
        trace_audio(editor)
        _play(editor)
        _state(editor, "playing")
        assert _near(_first_heard(editor), 0.6 * d)
        _state(editor, "stopped")
        wait_for_graph(editor, lambda s: _near(s["cursorMs"], 0.6 * d))


def test_a_moved_start_border_is_heard(opened) -> None:
    """The click inside the selection does not hide what was cut at its start."""
    editor, d = opened("cursor")
    plain_drag(editor, 0.7, 0.7)
    drag_handle(editor, "start", 0.1, 0.4)
    trace_audio(editor)
    _play(editor)
    _state(editor, "playing")
    assert _near(_first_heard(editor), 0.4 * d)


def test_a_repeat_goes_on_in_the_part_the_user_looks_at(opened) -> None:
    """The graph follows the sound to the end: that is not where the user looks."""
    editor, d = opened("view")
    set_repeat(editor, True)
    _zoom(editor, 0.4 * d, 0.7 * d)
    trace_audio(editor)
    _play(editor)
    assert all(_near(restart, 0.4 * d) for restart in wraps(_wait_for_wraps(editor, 2)))
