"""Writes addon/snappy_audio_editor/large_speech_models.json: Parakeet and Cohere, their files, and how well each model
of recognition does in each language.

Usage: large_speech_models.py FOLDER BENCHMARK DATE WHEELS
FOLDER: has the files of each model below its repository's name. BENCHMARK: benchmark.html of TinyASR's repository, of
DATE. Its figures are of Google's FLEURS: sentences that people read aloud, not the single words of cards.
WHEELS: has pypi.json (https://pypi.org/pypi/onnxruntime-ep-webgpu/json) and the wheels it names.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "addon" / "snappy_audio_editor" / "large_speech_models.json"
HOME = "https://huggingface.co/istupakov/{}/resolve/{}/"
# Codes of the benchmark and of the models that TinyASR calls otherwise.
CODES = {"zh": "zh-Hans", "ckb": "ku-Sorani", "kmr": "ku-Kurmanji", "uz": "uz-Latn"}
# As TinyASR's page calls them: our name for the model.
SCORED = {"tinyasr": "tinyasr", "parakeet_v3": "parakeet", "cohere_nano": "cohere-nano", "cohere": "cohere"}


class Model(NamedTuple):
    id: str
    name: str
    engine: str  # what the engine calls its kind
    licence: str
    repository: str
    commit: str
    files: tuple[str, ...]
    card: tuple[str, ...]  # its encoder for the graphics card


# onnxruntime's WebGPU plugin for each system that the engine is built for. Windows' D3D12 folder stays away: it is a
# preview that works in Developer Mode only, and without it the system's own is taken.
WHEELS = {
    "x86_64-linux": "manylinux_2_28_x86_64",
    "x86_64-win32": "win_amd64",
    "x86_64-darwin": "macosx_14_0_universal2",
    "aarch64-darwin": "macosx_14_0_universal2",
}
HALF = ("encoder-model.fp16.onnx",)
PARTS = ("vocab.txt", "config.json", "alignment.json", "decoder-model.int8.onnx", "encoder-model.int8.onnx")
MODELS = (
    Model(
        "parakeet",
        "Parakeet v3 (NVIDIA)",
        "parakeet",
        "CC BY 4.0",
        "parakeet-tdt-0.6b-v3-onnx",
        "14bad591109f9512ad41f964d38c55b3c5d4a67e",
        ("vocab.txt", "decoder_joint-model.int8.onnx", "encoder-model.int8.onnx"),
        HALF,
    ),
    Model(
        "cohere-nano",
        "Cohere Transcribe 2.0 Nano",
        "cohere",
        "Apache 2.0",
        "cohere-transcribe-2.0-nano-onnx",
        "973ca64d832712b3f731cf6c3aa6e36235400fe4",
        PARTS,
        HALF,
    ),
    Model(
        "cohere",
        "Cohere Transcribe 2.0",
        "cohere",
        "Apache 2.0",
        "cohere-transcribe-2.0-onnx",
        "28d8b61704957708101306f367928b2f0ecd1833",
        (*PARTS, "encoder-model.int8.onnx.data"),
        (*HALF, "encoder-model.fp16.onnx.data"),
    ),
)


def told(path: Path) -> dict[str, Any]:
    """``starts``: its first bytes, by which the download knows that it is not given another page."""
    with path.open("rb") as file:
        starts = file.read(4).hex()
        file.seek(0)
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    return {"file": path.name, "size": path.stat().st_size, "sha256": sha, "starts": starts}


def plugins(wheels: Path) -> dict[str, dict[str, Any]]:
    urls = {each["filename"]: each["url"] for each in json.loads((wheels / "pypi.json").read_text("utf-8"))["urls"]}
    found = {}
    for target, system in WHEELS.items():
        (name,) = (name for name in urls if name.endswith(f"-{system}.whl"))
        entry = told(wheels / name)
        del entry["file"]
        with zipfile.ZipFile(wheels / name) as wheel:
            inside = [
                one for one in wheel.namelist() if re.fullmatch(r"onnxruntime_ep_webgpu/\w+\.(so|dylib|dll)", one)
            ]
        # The plugin itself first, then what it loads.
        found[target] = {"url": urls[name], **entry, "libraries": sorted(inside, key=lambda one: "webgpu." not in one)}
    return found


def languages(readme: str) -> dict[str, str]:
    """Our code for each language in the head of a model's page: the model's own."""
    head = readme.split("---")[1]
    codes = re.search(r"^language:\n((?:\s+- \S+\n)+)", head, re.MULTILINE)
    assert codes is not None
    return {CODES.get(code, code): code for code in map(str, re.findall(r"- (\S+)", codes[1]))}


def scores(page: str) -> tuple[dict[str, dict[str, float]], list[str]]:
    """Also the languages whose errors are counted by characters: the page gives the same for both there."""
    by_character: list[str] = []
    found: dict[str, dict[str, float]] = {}
    row = re.compile(r'<tr class="data-row" data-lang="([^"]+)" data-kind="fleurs"(.*?)</tr>', re.DOTALL)
    for named, cells in row.findall(page):
        code = CODES.get(str(named), str(named))
        for cell in re.findall(r'<td class="num[^"]*"([^>]*)>', cells):
            values = dict(re.findall(r'data-(m|wer|cer)="([^"]*)"', cell))
            if values.get("m") in SCORED and values.get("wer"):
                found.setdefault(code, {})[SCORED[values["m"]]] = round(float(values["wer"]), 1)
            if values.get("m") == "tinyasr" and values.get("wer") == values.get("cer"):
                by_character.append(code)
    return found, by_character


def main(folder: str, benchmark: str, date: str, wheels: str) -> None:
    models = []
    for model in MODELS:
        home = Path(folder) / model.repository
        entry = {name: getattr(model, name) for name in ("id", "name", "engine", "licence")}
        entry["from"] = HOME.format(model.repository, model.commit)
        entry["languages"] = languages((home / "README.md").read_text(encoding="utf-8"))
        entry["files"] = [told(home / name) for name in model.files]
        entry["card"] = [told(home / name) for name in model.card]
        models.append(entry)
    found, by_character = scores(Path(benchmark).read_text(encoding="utf-8"))
    table = {"models": models, "plugins": plugins(Path(wheels)), "scores_of": date, "scores": found}
    table["by_character"] = by_character
    TABLE.write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
