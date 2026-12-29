"""The judge of the exact cuts, on sound it is given: what counts as a busy computer's gap, and what never does."""

from __future__ import annotations

from math import sin

import pytest

from tests.e2e import exact_sound
from tests.e2e.exact_sound import BLOCK, mended, passes, same, sounds_as

SOUND = [0.3 * sin(index / 9) + 0.1 * sin(index / 3.1) for index in range(1, 3504)]


def with_gap(size: int, at: int = 1000, lost: int = 0) -> list[float]:
    return [*SOUND[:at], *[0.0] * size, *SOUND[at + lost :]]


@pytest.fixture(autouse=True)
def on_a_busy_mac(monkeypatch) -> None:
    monkeypatch.setattr(exact_sound, "BUSY_MAC", True)


def test_a_gap_of_whole_blocks_is_the_computers() -> None:
    heard = [*[0.0] * 300, *with_gap(3 * BLOCK), *[0.0] * 200]
    assert same(heard, SOUND) != ""
    assert sounds_as(heard, SOUND) == ""


@pytest.mark.parametrize(
    "heard",
    [
        with_gap(BLOCK - 28),  # no whole block
        with_gap(BLOCK, lost=BLOCK),  # sound is missing
        with_gap(BLOCK, lost=5),
        with_gap(0, lost=1),
        with_gap(0)[:-40],  # ends too early
        [*SOUND, *SOUND[-300:]],  # too late
        [*SOUND[:1000], *[0.0] * 90_000],  # stands still for good
    ],
    ids=["part", "missing", "five-missing", "one-missing", "early", "late", "stands-still"],
)
def test_everything_else_is_a_fault(heard) -> None:
    assert sounds_as(heard, SOUND) != ""


def test_a_gap_spoils_no_other_pass() -> None:
    silence = [0.0] * 500
    heard = [*SOUND, *silence, *with_gap(2 * BLOCK), *silence, *SOUND, *silence]
    assert passes(heard, SOUND) == ["", "", ""]
    assert any(passes([*SOUND, *silence, *with_gap(BLOCK, lost=BLOCK), *silence, *SOUND], SOUND))


def test_no_gap_is_overlooked_elsewhere(monkeypatch) -> None:
    monkeypatch.setattr(exact_sound, "BUSY_MAC", False)
    assert sounds_as(with_gap(BLOCK), SOUND) != ""
    assert any(passes(with_gap(BLOCK), SOUND))


def test_what_is_right_stays_as_it_is() -> None:
    assert mended(SOUND, SOUND) == SOUND
