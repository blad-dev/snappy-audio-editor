"""Other people's add-ons, to be tested beside ours (tests/other-add-ons.toml).

    python scripts/other_addons.py fetch NAME FOLDER    its package, checked and unpacked, into FOLDER/<id>
    python scripts/other_addons.py newer                which of them have a newer version (needs gh)

Foreign code never lands on a developer's computer this way: ``fetch`` works on GitHub's machines only."""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

LIST = Path(__file__).resolve().parents[1] / "tests" / "other-add-ons.toml"


def known() -> dict[str, dict[str, Any]]:
    return {each["name"]: each for each in tomllib.loads(LIST.read_text(encoding="utf-8"))["add-on"]}


def unpack(package: bytes, sha256: str, folder: Path) -> None:
    """Only the very file that was read before, and nothing beside ``folder``."""
    if (found := hashlib.sha256(package).hexdigest()) != sha256:
        raise SystemExit(f"not the package that was looked at: {found} instead of {sha256}")
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        for name in archive.namelist():
            if not (folder / name).resolve().is_relative_to(folder.resolve()):
                raise SystemExit(f"{name} is not inside its folder")
        archive.extractall(folder)


def fetch(name: str, folder: Path) -> None:
    if "GITHUB_ACTIONS" not in os.environ:
        raise SystemExit("other people's add-ons are loaded on GitHub's machines only")
    one = known()[name]
    url = f"https://github.com/{one['repository']}/releases/download/{one['version']}/{one['file']}"
    with urllib.request.urlopen(url, timeout=120) as answer:  # nosec B310 - always https
        unpack(answer.read(), one["sha256"], folder / one["id"])
    print(f"{name} {one['version']} is in {folder / one['id']}")


def newer() -> list[str]:
    found = []
    for name, one in known().items():
        ask = ["gh", "api", f"repos/{one['repository']}/releases/latest", "--jq", ".tag_name"]
        last = subprocess.run(ask, capture_output=True, text=True, check=True).stdout.strip()
        if last != one["version"]:
            found.append(f"{name}: {last} instead of {one['version']}, https://github.com/{one['repository']}/releases")
    return found


def main() -> None:
    match sys.argv[1:]:
        case ["fetch", name, folder]:
            fetch(name, Path(folder))
        case ["newer"]:
            if found := newer():
                raise SystemExit("\n".join(["Newer versions of add-ons that we test beside ours:", *found]))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
