"""The engine in other distributions and on old processors: what is another rounding, and what a fault."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
elsewhere = pytest.importorskip("elsewhere", reason="needs numpy")


@pytest.mark.parametrize(
    "what",
    [
        "what differs is at -71 dB, +0 ms, +0.0 dB loud",
        "what differs is at -inf dB, +0 ms, -0.0 dB loud",
        "the same sound in another file (1000 → 1002 bytes)",
        "peaks: 3 of 900 values, the first 0.51234 → 0.51235",
    ],
)
def test_another_rounding_is_no_fault(what: str) -> None:
    assert not elsewhere.is_fault(what)


@pytest.mark.parametrize(
    "what",
    [
        "what differs is at -30 dB, +0 ms, +0.0 dB loud",
        "what differs is at -71 dB, +12 ms, +0.0 dB loud",
        "what differs is at nan dB, +0 ms, +0.0 dB loud",
        "what differs is at -71 dB, +0 ms, +0.0 dB loud; duration_ms: 1000 → 1012",
        "it works → the engine ended",
        "duration_ms: 1000 → 1012",
        ".mp3 became .wav",
        "pitch: [1, 2] → None",
    ],
)
def test_everything_else_is_one(what: str) -> None:
    assert elsewhere.is_fault(what)


@pytest.mark.skipif(sys.platform == "win32", reason="Linux containers, from Linux")
def test_a_container_sees_only_the_clips_and_has_no_network() -> None:
    command = elsewhere.in_container("fedora:latest", Path("/clips"), Path("/clips/snappy-engine"))
    assert command[command.index("--network") + 1] == "none"
    assert [command[at + 1] for at, part in enumerate(command) if part == "--volume"] == [
        "/clips:/clips",
        "/clips/snappy-engine:/snappy-engine:ro",
    ]
