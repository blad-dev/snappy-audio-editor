"""What one version of the add-on asks its engine for, for each operation with its settings: `dev.py diff` runs this
once with the last release's add-on and once with this one (scripts/differences.py).

`python requests_of.py ADDON < clips.json`; clips: {name: [path, folder for its files, length in ms]}. Prints
{name: {case: [method, params]}}. A case that a version cannot ask for is left out."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

MODELS_UP_TO = 30_000  # ms: a model takes a second for a minute of sound, and there are many cases
GRAPH = {
    "voice_range": ("general", "auto", "bass", "low", "high", "child"),
    "recording_condition": ("auto", "very_noisy", "noisy", "normal", "clean", "studio"),
    "smoothness": ("very_smooth", "raw", "balanced", "smooth"),
    "voice_lock": ("balanced", "loose", "stable"),
    "connect_short_dropouts_ms": (240, 0, 500),
}
DENOISERS = ("standard", "rnnoise", "dpdfnet", "voice_only")  # Dialogue's model is downloaded at its first use
LEVELS = ("gentle", "normal", "aggressive")


def settings() -> Iterator[tuple[str, str, dict[str, Any]]]:
    """Each case: its name, the operation, and the settings it changes."""
    for target in ("mp3", "m4a", "wav", "flac"):
        yield f"convert_{target}", "convert", {"output_format": target}
        yield f"faster_{target}", "faster", {"output_format": target}
    for step in (1.1, 1.5, 2.25, 5.0):
        yield f"faster_{step}", "faster", {"speed_step": step}
        yield f"slower_{step}", "slower", {"speed_step": step}
    for step in (7.5, 15.0, 40.0):
        yield f"volume_up_{step}", "volume_up", {"volume_step_db": step}
        yield f"volume_down_{step}", "volume_down", {"volume_step_db": step}
    yield "loudness", "loudness", {}
    for mode in LEVELS:
        yield f"compress_{mode}", "reduce_size", {"parameters": {"size_reduction_mode": mode}}
    for level in LEVELS:
        for detector in ("silencedetect", "silero_vad"):
            named = {"pause_aggressiveness": level, "pause_detection_algorithm": detector}
            yield f"pauses_{detector}_{level}", "remove_pauses", {"parameters": named}
    for method in ("speech", "decrackle", "declicker"):
        yield f"declick_{method}", "declick", {"declick_algorithm": method}
    yield "declick_speech_strong", "declick", {"declick_sensitivity": 80}
    for method in DENOISERS:
        yield f"denoise_{method}", "denoise", {"denoise_algorithm": method}
        yield f"denoise_{method}_only", "denoise", {"denoise_algorithm": method, "denoise_keeps_loudness": False}
    yield (
        "denoise_standard_plain",
        "denoise",
        {"denoise_algorithm": "standard", "deep_filter_post_filter": False, "denoise_keeps_loudness": False},
    )
    yield "denoise_dpdfnet_6", "denoise", {"denoise_algorithm": "dpdfnet", "dpdfnet_attn_limit_db": 6}
    for method in ("deep_filter", "wpe", "both"):
        yield f"dereverb_{method}", "dereverb", {"dereverb_algorithm": method}
        only = {"dereverb_algorithm": method, "dereverb_keeps_loudness": False}
        yield f"dereverb_{method}_only", "dereverb", only


def cases(clip: str, folder: str, duration_ms: int, config: dict[str, Any]) -> Iterator[tuple[str, str, Any]]:
    from snappy_audio_editor import jobs, operations

    def asked(name: str, operation: str, changed: dict[str, Any]) -> dict[str, Any] | None:
        now = {**config, **{key: value for key, value in changed.items() if key != "parameters"}}
        now = jobs.with_parameters(operation, now, changed.get("parameters", {}))
        if jobs.uses_model(operation, now) and duration_ms > MODELS_UP_TO:
            return None
        return jobs.job(operation, now, Path(clip), Path(folder), lambda _source: Path(folder) / f"{name}.pauses")

    for name, operation, changed in settings():
        try:
            params = asked(name, operation, changed)
        except ValueError:  # an operation that came later
            continue
        if params is not None:
            yield name, "render", {**params, "output_stem": name}
    graph = {name: values[0] for name, values in GRAPH.items()}
    quarter = duration_ms // 4
    parts = (("start", 0, quarter), ("middle", quarter, 3 * quarter), ("end", 3 * quarter, duration_ms))
    for part, start, end in parts:
        for how in ("delete", "keep"):
            name = f"{how}_{part}"
            yield name, "render", operations.region_params(clip, folder, name, start, end, keep=how == "keep")
    for mode in ("direct", "pitch_tier"):
        name = f"hum_{mode}"
        yield name, "render", operations.pitch_hum_params(clip, folder, name, mode, graph, "source")
    yield "graph", "analyze", {"path": clip, "settings": graph}
    for key, values in GRAPH.items():
        for value in values[1:]:
            yield f"graph_{key}_{value}", "analyze", {"path": clip, "settings": {**graph, key: value}}


def main() -> None:
    addon = Path(sys.argv[1])
    sys.path.insert(0, str(addon.parent))
    config = json.loads((addon / "config.json").read_text(encoding="utf-8"))
    asked = {}
    for clip, (path, folder, duration_ms) in json.load(sys.stdin).items():
        asked[clip] = {name: [method, params] for name, method, params in cases(path, folder, duration_ms, config)}
    json.dump(asked, sys.stdout)


if __name__ == "__main__":
    main()
