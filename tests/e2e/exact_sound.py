"""What is heard of a selection against what the finished file holds, sample by sample.

The editor's <audio> is recorded as the page sends it out (audible_capture.py) and the files are decoded by the same
page, everything at 48 kHz: there a millisecond is 48 samples, and a border always falls on one.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence
from math import sqrt
from pathlib import Path

from tests.e2e.audible_capture import finish_audible_capture, install_audible_capture
from tests.e2e.audible_scenarios import BUSY_MAC
from tests.e2e.conftest import ffmpeg_tool
from tests.e2e.editor_helpers import button_selector
from tests.e2e.helpers import run_js, trusted_pointer_to_selector, wait_for_js_condition

PER_MS = 48
RATE = PER_MS * 1000
BLOCK = 128  # samples: what an AudioContext handles at once
QUIET = 1.5 / 32768  # the copy the page plays has 16 bits


def decoded(editor, name: str) -> list[float]:
    """The media file ``name``, mixed to mono as the recording is. Of an Ogg Vorbis file the page also decodes the rest
    of the last block, which is no sound of the clip: every other player leaves it out."""
    run_js(
        editor.web,
        f"""
        window.__decoded = null;
        (async () => {{
          const file = await fetch("/" + encodeURIComponent({json.dumps(name)}));
          const sound = await new OfflineAudioContext(1, 1, {RATE}).decodeAudioData(await file.arrayBuffer());
          const channels = Array.from({{ length: sound.numberOfChannels }}, (_, index) => sound.getChannelData(index));
          const mixed = (_, at) => channels.reduce((sum, channel) => sum + channel[at], 0) / channels.length;
          window.__decoded = Array.from(channels[0], mixed);
        }})()
        """,
    )
    sound = wait_for_js_condition(editor.web, "window.__decoded", bool, timeout=20.0)
    return sound[: _vorbis_length(Path(editor.mw.col.media.dir()) / name)]


def left_out(file: Path, sound: Sequence[float]) -> int:
    """How many samples at the end of ``file`` the page left out of ``sound``: since Qt 6.12 it takes the first, silent
    block of an Ogg clip for a part of its sound, and one with all of its sound on one Ogg page ends too early."""
    return max(0, (_vorbis_length(file) or 0) - len(sound))


def _vorbis_length(file: Path) -> int | None:
    data = file.read_bytes()
    if data[28:35] != b"\x01vorbis":
        return None
    last, rate = data.rindex(b"OggS"), int.from_bytes(data[40:44], "little")
    if data.count(b"OggS") > 3:  # FFmpeg lets such a file start a little after 0, and knows it when it reads it
        command = [
            str(ffmpeg_tool("ffmpeg")),
            "-v",
            "error",
            "-i",
            str(file),
            "-ac",
            "1",
            "-bitexact",
            "-f",
            "wav",
            "-",
        ]
        wav = subprocess.run(command, capture_output=True, check=True).stdout
        return round((len(wav) - wav.index(b"data") - 8) / 2 * RATE / rate)
    return round(int.from_bytes(data[last + 6 : last + 14], "little") * RATE / rate)


def recorded(editor, play: Callable[[], object], ended: Callable[[], object], ms: int) -> list[float]:
    """What the field sends out from ``play`` until a moment after ``ended``, at most ``ms`` of it."""
    # The page makes its <audio> when the pointer reaches the toolbar. Where a display puts the pointer is chance.
    trusted_pointer_to_selector(editor.web, button_selector("play"), click=False)
    wait_for_js_condition(editor.web, "!!document.querySelector('.sae-controls audio')", bool, timeout=5.0)
    install_audible_capture(editor, max_duration_ms=ms, sample_rate=RATE)
    play()
    ended()
    status = "window.__saeAudibleCapture.status()"
    since = wait_for_js_condition(editor.web, status, bool)["totalFrames"]
    enough = min(ms * PER_MS, since + 150 * PER_MS)
    wait_for_js_condition(editor.web, status, lambda now: now["totalFrames"] >= enough, timeout=5.0)
    capture = finish_audible_capture(editor)
    assert capture["sampleRate"] == RATE
    return capture["samples"]


def sounding(samples: Sequence[float]) -> Sequence[float]:
    """``samples`` without the silence before and after them."""
    loud = [index for index, value in enumerate(samples) if abs(value) > QUIET]
    return samples[loud[0] : loud[-1] + 1] if loud else []


def passes(samples: Sequence[float], wanted: Sequence[float]) -> list[str]:
    """``same`` for each time that ``samples`` holds ``wanted`` in full, with any silence in between."""
    size = len(sounding(wanted))
    found = []
    at = 0
    while at < len(samples):
        if abs(samples[at]) <= QUIET:
            at += 1
            continue
        if at + size <= len(samples):
            if BUSY_MAC:
                samples = [*samples[:at], *mended(samples[at:], sounding(wanted))]
            found.append(same(samples[at : at + size], wanted))
        at += size
    return found


def mended(heard: Sequence[float], wanted: Sequence[float], within: float = QUIET) -> list[float]:
    """``heard`` without a busy computer's gaps: some blocks of nothing, and ``wanted`` goes on with its very next
    sample. On GitHub's Intel Macs one pass of 73 ms in 200 has one, with a plain <audio> as well (2026-12-29)."""
    heard = list(heard)
    first, at = _first(heard), _first(wanted)
    if first is None or at is None:
        return heard
    shift = first - at
    while at < len(wanted) and (here := shift + at) < len(heard):
        if abs(heard[here] - wanted[at]) <= within:
            at += 1
            continue
        gap = _gap(heard[here:], wanted[at : at + BLOCK], within)
        if not gap:
            break
        print(f"a gap of {gap // BLOCK} blocks at {at / PER_MS:.2f} ms")
        del heard[here : here + gap]
    return heard


def _gap(heard: Sequence[float], goes_on: Sequence[float], within: float) -> int:
    """The size of the gap that ``heard`` begins with, if ``goes_on`` follows it, else 0."""
    silent = next((index for index, value in enumerate(heard) if value), 0)  # to its very end: it stands still
    return next(
        (
            gap
            for gap in range(BLOCK, silent + 5, BLOCK)  # the sound's own first samples may be 0
            if all(abs(a - b) <= within for a, b in zip(heard[gap : gap + BLOCK], goes_on, strict=False))
        ),
        0,
    )


def sounds_as(heard: Sequence[float], wanted: Sequence[float], within: float = QUIET) -> str:
    """``same`` for what was heard: a busy computer's gaps are not the cut's. In a file none is ever left out."""
    return same(mended(heard, wanted, within) if BUSY_MAC else heard, wanted, within)


def same(heard: Sequence[float], wanted: Sequence[float], within: float = QUIET) -> str:
    """ "" if ``heard`` is ``wanted`` and else silence, each sample at most ``within`` off; else what is different."""
    first, begins = _first(heard), _first(wanted)
    if first is None or begins is None:
        return f"nothing heard ({len(heard)} samples of {len(wanted)})"
    if _worst(heard, wanted, first - begins) <= within:
        return ""
    loud, sound = sounding(heard), sounding(wanted)
    lag = _lag(loud, sound, len(sound) // 2)
    worst = _worst(heard, wanted, first - begins + lag)
    end = len(loud) - lag - len(sound)
    return (
        f"starts {-lag / PER_MS:+.2f} ms and ends {end / PER_MS:+.2f} ms off, or a sample is ({worst:.5f})"
        if worst > within
        else ""
    )


def _first(samples: Sequence[float]) -> int | None:
    return next((index for index, value in enumerate(samples) if abs(value) > QUIET), None)


def _worst(heard: Sequence[float], wanted: Sequence[float], shift: int) -> float:
    """The largest difference when ``wanted`` begins at ``shift`` of ``heard``; where one has none is silence."""
    at = lambda sound, index: sound[index] if 0 <= index < len(sound) else 0.0  # noqa: E731
    span = range(min(0, shift), max(len(heard), len(wanted) + shift))
    return max(abs(at(heard, index) - at(wanted, index - shift)) for index in span)


def place(heard: Sequence[float], wanted: Sequence[float]) -> tuple[int, int]:
    """How many samples ``heard`` starts and ends after ``wanted``, for a sound that was encoded anew."""
    middle = len(wanted) // 2
    shift = _lag(heard, wanted, middle)
    return -shift, len(heard) - shift - len(wanted)


def _lag(heard: Sequence[float], wanted: Sequence[float], at: int, size: int = 960, reach: int = 1600) -> int:
    """Where in ``heard`` the sound at ``at`` of ``wanted`` is, against where it should be: the best match."""
    piece = wanted[at : at + size]

    def likeness(lag: int) -> float:
        there = heard[max(0, at + lag) : max(0, at + lag) + size]
        if at + lag < 0 or len(there) < len(piece):
            return -1.0
        power = sqrt(sum(value * value for value in there)) or 1.0
        return sum(a * b for a, b in zip(piece, there, strict=True)) / power

    return max(range(-reach, reach + 1), key=likeness)
