"""One audio operation with settings of its own as an engine job; pure. Presets, Batch and triggers share it.

Port of the original's effective_config_for_operation and of the steps of its preset runner.
"""

from __future__ import annotations

from contextlib import suppress
from datetime import datetime
from pathlib import Path
from shutil import disk_usage
from typing import TYPE_CHECKING, Any

from .contracts import SIZE_REDUCTION_LEVELS
from .l10n import tr
from .operations import (
    PAUSE_KEYS,
    SIZE_REDUCTION_CAPS,
    EditConfig,
    EditState,
    already_in_format,
    compress_params,
    convert_params,
    declick_params,
    denoise_params,
    dereverb_params,
    loudness_params,
    make_output_stem,
    render_params,
    shorten_pauses_params,
)
from .toolbar import LIMIT, compress_settings, pause_settings, quick_settings, quick_value

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

ROOM = 1 << 20  # what Anki needs beside the file

# The operations that make a new file, by their names in the config (F-BAT-01, F-PRE-01, F-TRG-01).
TRANSFORMS = (
    "convert",
    "reduce_size",
    "denoise",
    "dereverb",
    "declick",
    "remove_pauses",
    "slower",
    "faster",
    "volume_down",
    "volume_up",
    "loudness",
)


def with_parameters(operation: str, config: Mapping[str, Any], parameters: Mapping[str, Any]) -> dict[str, Any]:
    """``config`` with the operation's own ``parameters``; one that is no value of its setting changes nothing."""

    def given(key: str, name: str | None = None) -> dict[str, Any]:
        value = quick_value(key, parameters.get(name or key))
        return {} if value is None else {key: value}

    if operation == "convert":
        return {**config, **given("output_format", "target_format")}
    if operation == "reduce_size":
        mode = given("size_reduction_mode")
        caps = {key: value for name in SIZE_REDUCTION_CAPS for key, value in given(name).items()}
        if mode and not caps:  # a level alone means the level's own caps, not the saved ones
            level = SIZE_REDUCTION_LEVELS[mode["size_reduction_mode"]]
            caps = {key: level[key.removeprefix("size_reduction_")] for key in SIZE_REDUCTION_CAPS}
        return {**config, **mode, **caps}
    if operation == "dereverb":
        return {**config, **given("dereverb_algorithm")}
    if operation == "declick":
        keys = ("declick_algorithm", "declick_sensitivity", "declick_strength", "declick_max_click_ms")
        return {**config, **{name: value for key in keys for name, value in given(key).items()}}
    result = {**config, **given("speed_step"), **given("volume_step_db"), **given("denoise_algorithm"), **given(LIMIT)}
    if operation == "remove_pauses":
        chosen = {**config, **given("pause_aggressiveness"), **given("pause_detection_algorithm")}
        settings = pause_settings(chosen)
        keys = PAUSE_KEYS[settings["pause_detection_algorithm"]]
        numbers = {k: v for field, key in keys.items() for k, v in given(key, f"pause_{field}").items()}
        if not numbers:  # a level alone means the level's own numbers, not the saved ones
            names = ("pause_aggressiveness", "pause_detection_algorithm")
            settings = pause_settings({name: settings[name] for name in names})
        result |= {**settings, **numbers}
    return result


def uses_model(operation: str, config: Mapping[str, Any]) -> bool:
    """Whether the job loads a neural model: it then stays loaded for the next one (SPEC §5.2)."""
    if operation == "dereverb":
        return quick_settings(dict(config))["dereverb_algorithm"] != "wpe"
    if operation != "remove_pauses":
        return operation == "denoise"
    detector = str(config["pause_detection_algorithm"])
    return detector == "silero_vad" or bool(config[PAUSE_KEYS[detector]["preprocess_denoise"]])


def job(
    operation: str,
    config: dict[str, Any],
    source: Path,
    output_dir: Path,
    artifact_dir: Callable[[str], Path],
    *,
    name: str | None = None,
) -> dict[str, Any] | None:
    """The engine `render` params that run ``operation`` on ``source`` with ``config`` (see with_parameters).

    None when converting would change nothing. The output is named after ``name`` (else the source), and
    ``artifact_dir(filename)`` is where Shorten Pauses keeps its run (F-OPS-11).
    """
    name = name or source.name
    output_format = quick_value("output_format", config.get("output_format")) or "source"
    where = (str(source), str(output_dir))
    if operation == "convert":
        if already_in_format(source.name, str(output_format)) is not None:
            return None
        return convert_params(*where, make_output_stem(name, output_format), str(output_format))
    if operation == "reduce_size":
        return compress_params(*where, make_output_stem(name, "mp3"), compress_settings(config))
    stem = make_output_stem(name, output_format)
    quick: Mapping[str, Any] = quick_settings(config)
    if operation == "denoise":
        return denoise_params(
            *where,
            stem,
            quick["denoise_algorithm"],
            output_format,
            post_filter=bool(config.get("deep_filter_post_filter", True)),
            limit_db=quick[LIMIT],
            keep_loudness=bool(config.get("denoise_keeps_loudness", True)),
        )
    if operation == "remove_pauses":
        return shorten_pauses_params(
            *where,
            stem,
            pause_settings(config),
            {**config, "output_format": output_format},
            str(artifact_dir(source.name)),
            datetime.now(),
            limit_db=quick[LIMIT],
        )
    if operation == "dereverb":
        keep_loudness = bool(config.get("dereverb_keeps_loudness", True))
        return dereverb_params(*where, stem, quick["dereverb_algorithm"], output_format, keep_loudness=keep_loudness)
    if operation == "declick":
        return declick_params(*where, stem, quick, output_format)
    if operation == "loudness":
        return loudness_params(*where, stem, output_format)
    if operation not in TRANSFORMS:
        raise ValueError(f"Unsupported audio operation: {operation}")
    state = EditState().apply(operation.replace("_", "-"), EditConfig.from_config(config))
    return render_params(*where, stem, state, output_format)


class NoRoomError(Exception):
    """In place of what Anki says when the disk is full, which is about its database."""


def add_file(media: Any, made: Path) -> str:
    """``made`` in the collection's media; the name it has there."""
    try:
        return str(media.add_file(str(made)))
    except Exception as error:
        if disk_usage(media.dir()).free > made.stat().st_size + ROOM:
            raise
        raise NoRoomError(tr("The disk is full. Nothing was changed. Make some room, and try again.")) from error


def discard(made: Path) -> None:
    """Delete a file the engine made and nobody needs any more. Windows refuses while a virus scanner reads it: the
    work it was made for is done all the same, and its folder goes when Anki closes."""
    with suppress(OSError):
        made.unlink(missing_ok=True)
