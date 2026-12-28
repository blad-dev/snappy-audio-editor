"""Write tests/goldens/declick.json: what the original's Mouth De-click makes of real clicks, for tests/declick.rs.

The original add-on's own code (its commit ffa68d02, release 2.0.1: audio_declick*.py) runs here with numpy, on qubodup's
recording of mouth clicks (CC0, https://freesound.org/people/qubodup/sounds/861353/) and on speech with one of those
clicks. Run from the repository root:

    .venv/bin/python engine/crates/ops/tests/make_declick_goldens.py [--out FILE] [more recordings]

Each case has the samples as 16-bit numbers and, of the result, only the runs that differ from them.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import subprocess
import sys
import tempfile
import types
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
COMMIT = "ffa68d02"
FFMPEG = next(ROOT.glob("engine/third_party/build/*/prefix/bin/ffmpeg"))
SPEECH = ROOT / "engine/crates/praat/tests/fixtures/vertrag_44k_stereo.mp3"


def of_original(path: str) -> bytes:
    return subprocess.run(["git", "show", f"{COMMIT}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout


def load_original(folder: Path):
    package = folder / "original"
    package.mkdir()
    for name in ("audio_declick_dsp", "audio_declick_filters", "audio_declick_settings", "audio_declick_spectral",
                 "audio_dereverb_settings"):
        (package / f"{name}.py").write_bytes(of_original(f"addon/anki_audio_quick_editor/{name}.py"))
    module = types.ModuleType("original")
    module.__path__ = [str(package)]
    sys.modules["original"] = module
    from original.audio_declick_dsp import process_declick
    from original.audio_declick_settings import DeclickSettings

    return process_declick, DeclickSettings


def click(name: str) -> np.ndarray:
    with wave.open(io.BytesIO(of_original(f"tests/fixtures/audio/{name}.wav"))) as stream:
        return np.frombuffer(stream.readframes(stream.getnframes()), "<i2")


def decoded(source: Path | np.ndarray, rate: int, channels: int, *more: str) -> np.ndarray:
    data = None
    if isinstance(source, np.ndarray):
        file = io.BytesIO()
        with wave.open(file, "wb") as stream:
            stream.setparams((1, 2, 48000, 0, "NONE", ""))
            stream.writeframes(source.tobytes())
        data, source = file.getvalue(), "pipe:0"
    command = [FFMPEG, "-v", "error", "-i", source, *more, "-ar", str(rate), "-ac", str(channels)]
    command += ["-c:a", "pcm_s16le", "-f", "wav", "pipe:1"]
    made = subprocess.run(command, input=data, check=True, capture_output=True).stdout
    return np.frombuffer(made[made.index(b"data") + 8:], "<i2").reshape(-1, channels)


def runs(before: np.ndarray, after: np.ndarray) -> list:
    changed = np.flatnonzero(before != after)
    if not len(changed):
        return []
    parts = np.split(changed, np.flatnonzero(np.diff(changed) > 8) + 1)
    return [[int(part[0]), [round(float(value), 9) for value in after[part[0]:part[-1] + 1]]] for part in parts]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "goldens/declick.json")
    parser.add_argument("more", type=Path, nargs="*")
    options = parser.parse_args()
    algorithms = ("speech", "decrackle", "declicker")
    wet, single = click("qubodup-wet-clicks"), click("qubodup-isolated-click")
    speech = decoded(SPEECH, 48000, 1, "-t", "0.6")[:, 0].astype(int)
    at = len(speech) // 2
    speech[at:at + len(single)] += single
    clicked = np.clip(speech, -32768, 32767).astype("<i2")
    inputs = [("clicks", decoded(wet, rate, 1), rate) for rate in (8000, 11025, 22050, 48000)]
    inputs.append(("speech", np.stack([clicked, decoded(SPEECH, 48000, 1, "-t", "0.6")[:, 0]], axis=1), 48000))
    inputs.append(("clicks", decoded(wet, 96000, 1, "-t", "0.25"), 96000))
    plain = [(algorithm, 50, 100, 5.0) for algorithm in algorithms]
    others = [("speech", 100, 100, 5.0), ("speech", 0, 100, 5.0), ("speech", 80, 40, 1.5), ("decrackle", 100, 70, 3.0),
              ("declicker", 90, 100, 0.1), ("declicker", 100, 25, 2.2)]
    for path in options.more:
        inputs += [(path.name, decoded(path, rate, channels), rate) for rate, channels in ((44100, 2), (48000, 1), (16000, 1))]
    with tempfile.TemporaryDirectory() as folder:
        process, settings = load_original(Path(folder))
        cases = []
        for name, samples, rate in inputs:
            channels = [(channel / 32768).tolist() for channel in samples.T]
            results = []
            for values in plain + (others if rate == 48000 or options.more else []):
                output = process(channels, rate, settings(*values))
                changed = [runs(np.array(a), np.array(b)) for a, b in zip(channels, output, strict=True)]
                results.append({"settings": values, "changed": changed})
            data = base64.b16encode(samples.tobytes()).decode()
            cases.append({"name": name, "rate": rate, "channels": samples.shape[1], "samples": data, "results": results})
            print(name, rate, samples.shape, [sum(len(run[1]) for part in r["changed"] for run in part) for r in results])
    options.out.write_text(json.dumps(cases, separators=(",", ":")).replace('{"name"', '\n{"name"') + "\n")


main()
