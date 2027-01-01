"""Suite #1 (SPEC §8.3, §8.4): the original add-on's own code and the engine edit and analyze every clip of the corpus;
the results must be the same. Run by `scripts/dev.py diff`. The neural operations are compared in
engine/crates/neural/tests and engine/crates/engine/tests, with goldens: the original has no Linux tools for them."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pytest
from snappy_audio_editor.operations import (
    PAUSE_KEYS,
    EditState,
    compress_params,
    convert_params,
    pitch_hum_params,
    region_params,
    render_params,
    shorten_pauses_params,
)

from tests.corpus.build import MANIFEST
from tests.diff.conftest import Engine, tool

FORMATS = ("source", "mp3", "m4a", "wav", "flac")
WITHOUT_LENGTH = {"adts.aac"}
# C59: a cut holds the samples that the page plays. The original goes by the file's time stamps, which are 128 samples
# late in this Ogg and jump at the damaged places. engine/crates/engine/tests/stdio.rs says what the Ogg's cuts hold.
CUT_BY_SAMPLES = {"speech.ogg", "damaged/flipped.flac", "damaged/flipped.mp3"}
LAST_BLOCKS = 48000 * 2 * 3 // 5  # bytes: 0.1 s or more, in which an encoder hides one sample more
SAME_SOUND = 0.05  # of the sound's energy
QUIET = 10 ** (-70 / 20)
LEVELS = ("gentle", "normal", "aggressive")
GRAPH = {
    "voice_range": ("general", "bass", "low", "high", "child"),
    "recording_condition": ("auto", "very_noisy", "noisy", "normal", "clean", "studio"),
    "smoothness": ("very_smooth", "raw", "balanced", "smooth"),
    "voice_lock": ("balanced", "loose", "stable"),
    "connect_short_dropouts_ms": (240, 0, 500),
}


class Case(NamedTuple):
    name: str
    params: dict[str, Any]
    old: Callable[[], Any]  # the original's AudioProcessingResult
    to_the_end: bool = False  # a cut that takes the clip's end along


def cases(original: Any, clip: Path, folder: Path, duration_ms: int) -> Iterator[Case]:
    """Every operation on one clip, with every preset of its parameters."""
    source, out = str(clip), str(folder)

    def config(**values: Any) -> Any:
        return original.state.AudioProcessingConfig(ffmpeg_path=str(tool("ffmpeg")), **values)

    def edit(name: str, speed: float, volume: float, target: str = "source") -> Case:
        state = original.state.AudioEditState(source, speed=speed, volume_db=volume)
        settings = config(output_format=target)
        return Case(
            name,
            render_params(source, out, name, EditState(speed, volume), target),
            lambda: original.processor.render_audio(clip, state, settings),
        )

    for speed in (0.2, 0.67, 1.1, 1.5, 2.25, 5.0):
        yield edit(f"speed_{speed}", speed, 0.0)
    for volume in (-40.0, -15.0, 7.5, 15.0, 40.0):
        yield edit(f"volume_{volume}", 1.0, volume)
    for target in FORMATS:
        yield edit(f"both_{target}", 1.5, 15.0, target)
        if target != "source":
            yield Case(
                f"convert_{target}",
                convert_params(source, out, f"convert_{target}", target),
                lambda target=target: original.rendering.render_converted_audio(clip, config(), target),
            )
    for mode, *caps in (
        ("gentle", 128, 44100, 2),
        ("normal", 96, 44100, 1),
        ("aggressive", 48, 24000, 1),
        ("normal", 32, 16000, 2),
    ):
        keys = ("size_reduction_bitrate_kbps", "size_reduction_sample_rate_hz", "size_reduction_channels")
        values = {"size_reduction_mode": mode, **dict(zip(keys, caps, strict=True))}
        name = f"compress_{mode}_{caps[0]}"
        yield Case(
            name,
            compress_params(source, out, name, values),
            lambda values=values: original.rendering.render_size_reduced_audio(clip, config(**values)),
        )
    quarter = duration_ms // 4
    for start, end in ((0, quarter), (quarter, 3 * quarter), (3 * quarter, duration_ms)):
        for keep in (False, True):
            name = f"{'keep' if keep else 'delete'}_{start}_{end}"
            render = getattr(original.rendering, f"render_audio_region_{'kept' if keep else 'deleted'}")
            yield Case(
                name,
                region_params(source, out, name, start, end, keep=keep),
                lambda render=render, start=start, end=end: render(clip, start, end, config()),
                (end == duration_ms) == keep,
            )
    for level in LEVELS:
        settings = original.state.AudioProcessingConfig.from_config(
            {
                "ffmpeg_path": str(tool("ffmpeg")),
                "pause_aggressiveness": level,
                "pause_silencedetect_preprocess_denoise": False,  # it needs the original's DPDFNet program
            }
        )
        pauses = {
            "pause_detection_algorithm": "silencedetect",
            "pause_aggressiveness": level,
            **{key: getattr(settings, key) for key in PAUSE_KEYS["silencedetect"].values()},
        }
        name = f"pauses_{level}"
        yield Case(
            name,
            shorten_pauses_params(source, out, name, pauses, {}, str(folder / name), datetime.now(UTC), limit_db=12),
            lambda settings=settings: original.processor.render_audio(
                clip,
                original.state.AudioEditState(source).toggle_internal_pauses(),
                settings,
                artifact_root=folder / "original_artifacts",
            ),
        )
    if duration_ms > 60_000:
        return  # the original hums in Python, for minutes
    graph = {name: values[0] for name, values in GRAPH.items()}
    sound = as_played(clip, folder)
    for mode, render in (
        ("direct", original.hum.render_pitch_hum_audio),
        ("pitch_tier", original.hum.render_pitch_tier_hum_audio),
    ):
        yield Case(
            f"hum_{mode}",
            pitch_hum_params(str(sound), out, f"hum_{mode}", mode, graph, "source"),
            lambda render=render: render(sound, config()),
        )


def as_played(clip: Path, folder: Path) -> Path:
    """C61: an MP3 as FFmpeg and the page decode it. The original read it with Praat's own reader, which puts the sound
    14 to 66 ms beside the one that is played. Every other clip stays what it is, and so does an MP3 without sound."""
    if clip.suffix != ".mp3":
        return clip
    wav = folder / "as_played.wav"
    command = [str(tool("ffmpeg")), "-v", "quiet", "-y", "-i", str(clip), "-c:a", "pcm_s24le", str(wav)]
    return wav if subprocess.run(command, check=False).returncode == 0 else clip


def nearly(old: list[list[Any]], new: list[list[Any]]) -> list[list[Any]]:
    """``new`` with the values of ``old`` where only the 24 bits of ``as_played`` part them. They tip one point in a
    hundred over at most; engine/crates/engine/tests/stdio.rs compares with all of FFmpeg's bits, to the last one."""
    if len(old) != len(new):
        return new
    close = [
        a[0] == b[0] and a[3] == b[3] and abs((a[1] or 0) - (b[1] or 0)) < 0.01 and abs(a[2] - b[2]) < 1e-4
        for a, b in zip(old, new, strict=True)
    ]
    return old if close.count(False) <= len(old) / 100 else new


def pcm(path: Path) -> bytes:
    command = [str(tool("ffmpeg")), "-v", "error", "-i", str(path), "-c:a", "pcm_s24le", "-f", "wav", "-bitexact", "-"]
    return subprocess.run(command, check=True, capture_output=True).stdout


def but_for_the_end(old: bytes, new: bytes) -> bool:
    """C59: a part up to the clip's end has its last samples, less than 1 ms, where the original stops at a whole ms."""
    both = min(len(old), len(new))
    size = max(0, both - LAST_BLOCKS)
    if old[100:size] != new[100:size] or abs(len(old) - len(new)) > LAST_BLOCKS:  # 100: the length in the header
        return False
    before, now = samples(old[100:both]), samples(new[100:both])
    # The end is another encoding of the same sound: what differs is far softer than the sound itself.
    return bool(np.sum((before - now) ** 2) <= max(np.sum(before**2) * SAME_SOUND, len(before) * QUIET**2))


def samples(data: bytes) -> np.ndarray:
    """Of 24 bits, from -1 to 1."""
    raw = np.frombuffer(data[: len(data) // 3 * 3], np.uint8).reshape(-1, 3)
    padded = np.zeros((len(raw), 4), np.uint8)
    padded[:, 1:] = raw
    return padded.view("<i4")[:, 0] / 2**31


def test_the_end_of_a_short_clip_is_compared_too() -> None:
    def sound(level: float) -> bytes:
        wave = (np.sin(np.arange(15_000) / 9) * level * 2**31).astype("<i4")
        return bytes(100) + wave.view(np.uint8).reshape(-1, 4)[:, 1:].tobytes()

    loud = sound(0.5)
    assert but_for_the_end(loud, sound(0.4999)) and but_for_the_end(loud, loud[:-144])
    assert not but_for_the_end(loud, sound(0)) and not but_for_the_end(sound(0), loud)
    assert but_for_the_end(sound(0), sound(0.000001))


def difference(case: Case, engine: Engine, original: Any) -> str | None:
    """What is wrong with the engine's file; None if it is the original's."""
    try:
        old: Path | None = case.old().output_path
    except (original.errors.AudioProcessingError, original.errors.InvalidEditStateError) as error:
        old, refused = None, f"{type(error).__name__}: {error}"
    except Exception as error:  # parselmouth's own, for a file Praat cannot read
        old, refused = None, f"{type(error).__name__}: {error}"
    else:
        refused = ""
    reply = engine.ask("render", case.params)
    if old is None and case.name.startswith("hum_") and "Not an audio file" in refused:
        return None  # C10: Praat cannot read this format, so the original hummed none of it; the engine may
    if old is None and "is not supported by the libopus encoder" in refused:
        return None  # C7: the original could not edit Vorbis in .oga and .webm
    if old is None or "error" in reply:
        if old is None and "error" in reply:
            return None
        new = reply.get("error", {}).get("message", "a file")
        return f"{case.name}: the original gave {refused[-250:] or 'a file'}, the engine {new[:150]}"
    new = Path(reply["ok"]["output"])
    try:
        if old.suffix != new.suffix:
            return f"{case.name}: {old.suffix} became {new.suffix}"
        if old.read_bytes() != new.read_bytes() and (before := pcm(old)) != (now := pcm(new)):
            if case.to_the_end and but_for_the_end(before, now):
                return None
            sizes = f"{old.stat().st_size} and {new.stat().st_size} bytes"
            return f"{case.name}: other samples ({sizes}); {' '.join(reply['ok']['ffmpeg_equivalent'])[-300:]}"
        return None
    finally:
        old.unlink()
        new.unlink()


def tell_the_length(original: Any, clip: Path, duration_ms: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """C11: the original went by FFmpeg's guess for a file that says no length. Told the length, it makes our files."""
    guess = original.processor.probe_duration_ms

    def told(path: Any, *more: Any, **options: Any) -> int:
        return duration_ms if Path(path) == clip else guess(path, *more, **options)

    package = original.processor.__name__.rpartition(".")[0]
    for module in [module for name, module in sys.modules.items() if name.startswith(package)]:
        if getattr(module, "probe_duration_ms", None) is guess:
            monkeypatch.setattr(module, "probe_duration_ms", told)


@pytest.mark.parametrize("name", MANIFEST["clips"])
def test_the_engine_makes_the_originals_files(
    name: str,
    corpus: dict[str, Path],
    engine: Engine,
    original: Any,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clip = corpus[name]
    probe = engine.ask("probe", {"path": str(clip)})
    duration_ms = probe.get("ok", {}).get("duration_ms", 0)
    if name in WITHOUT_LENGTH:
        tell_the_length(original, clip, duration_ms, monkeypatch)
    todo = list(cases(original, clip, folder, duration_ms))
    if name in CUT_BY_SAMPLES:
        todo = [case for case in todo if not case.name.startswith(("keep_", "delete_"))]
    with ThreadPoolExecutor(4) as pool:
        found = [text for text in pool.map(lambda case: difference(case, engine, original), todo) if text]
    assert not found, f"{len(found)} of {len(todo)} differ:\n" + "\n".join(found)


def settings() -> Iterator[dict[str, Any]]:
    """The saved defaults, then each other value of each graph setting."""
    defaults = {name: values[0] for name, values in GRAPH.items()}
    yield defaults
    for name, values in GRAPH.items():
        for value in values[1:]:
            yield {**defaults, name: value}


# Not the ten minutes: the original compares each point with every other, in Python.
@pytest.mark.parametrize("name", [name for name in MANIFEST["clips"] if name != "ten_minutes.mp3"])
def test_the_engine_draws_the_originals_graph(
    name: str, corpus: dict[str, Path], engine: Engine, original: Any, folder: Path
) -> None:
    clip = corpus[name]
    played = as_played(clip, folder)
    found = []
    for graph in settings():
        config = original.state.AudioProcessingConfig(
            ffmpeg_path=str(tool("ffmpeg")), **{f"graph_{key}": value for key, value in graph.items()}
        )
        try:
            old: Any = original.prosody.analyze_with_praat(played, config).to_payload()
        except Exception as error:
            old = f"{type(error).__name__}: {error}"
        reply = engine.ask("analyze", {"path": str(clip), "settings": graph})
        if isinstance(old, str) and reply.get("ok", {}).get("decoder") == "ffmpeg":
            continue  # Praat cannot read it: the original drew its own rough graph, v2 decodes it for Praat
        if "error" in reply or isinstance(old, str):
            if "error" not in reply or not isinstance(old, str):
                found.append(f"{graph}: the original gave {str(old)[:150]}, the engine {str(reply)[:150]}")
            continue
        new = reply["ok"]
        points = [
            [at, hz, norm, hz is not None]
            for at, hz, norm in zip(new["times_ms"], new["pitch_hz"], new["intensity"], strict=True)
        ]
        if played != clip:
            points = nearly(old["points"], points)
            old["durationMs"] = original.processor.probe_duration_ms(clip, config)
        same = (
            points == old["points"]
            and new["duration_ms"] == old["durationMs"]
            and [new["pitch_min_hz"], new["pitch_max_hz"]]
            == pytest.approx([old["pitchMinHz"], old["pitchMaxHz"]], abs=0.01 if played != clip else 0, rel=0)
        )
        if not same:
            wrong = sum(a != b for a, b in zip(points, old["points"], strict=False))
            found.append(
                f"{graph} ({old['analyzerName']}, {new['decoder']}): {len(old['points'])} and {len(points)} points, "
                f"{wrong} differ; {old['durationMs']} and {new['duration_ms']} ms"
            )
    assert not found, f"{len(found)} differ:\n" + "\n".join(found)
