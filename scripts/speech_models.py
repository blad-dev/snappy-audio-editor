"""Writes addon/snappy_audio_editor/speech_models.json: every model of TinyASR, its languages and its checksum.

Usage: speech_models.py SUMS COMMIT
SUMS: a text file with a line "name size sha256" for each file of the repository's ``models/`` at COMMIT. The languages
are read from the first bytes of each model.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "addon" / "snappy_audio_editor" / "speech_models.json"
HOME = "https://raw.githubusercontent.com/dkaraush/tinyasr/{}/models/"
HEAD = 200_000  # the settings stand before the weights


def languages(head: bytes) -> list[str]:
    """The codes in the settings of a model: "lang.0" = "fr", each text after its length in two bytes."""
    found: dict[int, str] = {}
    for match in re.finditer(rb"(..)lang\.(\d+)(?=[^.\d])", head, re.DOTALL):
        if int.from_bytes(match[1], "little") == len(b"lang.") + len(match[2]):
            size = int.from_bytes(head[match.end() : match.end() + 2], "little")
            code = head[match.end() + 2 : match.end() + 2 + size]
            if re.fullmatch(rb"[a-z]{2,3}(-[A-Z][a-z]+)?", code):
                found[int(match[2])] = code.decode()
    return [found[number] for number in sorted(found)]


def main(sums: str, commit: str) -> None:
    home = HOME.format(commit)
    models, apart = [], {}
    for line in Path(sums).read_text(encoding="utf-8").splitlines():
        name, size, sha = line.split()
        if name == "tinylid.bin.gz":
            apart = {"file": name, "size": int(size), "sha256": sha}
        if not name.endswith(".tzf.gz"):
            continue
        asked = urllib.request.Request(home + name, headers={"Range": f"bytes=0-{HEAD}"})
        with urllib.request.urlopen(asked, timeout=60) as answer:
            head = zlib.decompressobj(31).decompress(answer.read(HEAD))
        codes = languages(head)
        if not codes:
            raise SystemExit(f"{name}: no languages found in its first bytes")
        models.append({"file": name, "languages": codes, "size": int(size), "sha256": sha})
        print(name, *codes)
    lines = ",\n".join("    " + json.dumps(model) for model in sorted(models, key=lambda each: each["file"]))
    TABLE.write_text(
        f'{{\n  "from": "{home}",\n  "languages": {json.dumps(apart)},\n  "models": [\n{lines}\n  ]\n}}\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
