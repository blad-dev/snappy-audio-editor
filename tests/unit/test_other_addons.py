"""Other people's add-ons (scripts/other_addons.py): only the package that was looked at, only on GitHub's machines."""

from __future__ import annotations

import hashlib
import io
import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import other_addons


def package(name: str) -> tuple[bytes, str]:
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        archive.writestr(name, "x = 1")
    return made.getvalue(), hashlib.sha256(made.getvalue()).hexdigest()


def test_the_package_is_unpacked_if_it_is_the_very_one(tmp_path) -> None:
    content, sha256 = package("__init__.py")
    other_addons.unpack(content, sha256, tmp_path / "1")
    assert (tmp_path / "1" / "__init__.py").read_text() == "x = 1"


def test_another_package_is_refused_before_it_is_opened(tmp_path) -> None:
    content, _ = package("__init__.py")
    with pytest.raises(SystemExit, match="not the package that was looked at"):
        other_addons.unpack(content, "0" * 64, tmp_path / "1")
    assert not (tmp_path / "1").exists()


def test_a_file_that_would_land_elsewhere_is_refused(tmp_path) -> None:
    content, sha256 = package("../beside.py")
    with pytest.raises(SystemExit, match="not inside"):
        other_addons.unpack(content, sha256, tmp_path / "1")
    assert not (tmp_path / "beside.py").exists()


def test_nothing_is_loaded_on_a_developers_computer(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(other_addons.urllib.request, "urlopen", lambda *_, **__: pytest.fail("it was loaded"))
    with pytest.raises(SystemExit, match="GitHub's machines only"):
        other_addons.fetch("hypertts", tmp_path)


def test_each_says_all_that_is_needed() -> None:
    for name, one in other_addons.known().items():
        assert set(one) - {"config"} == {"name", "id", "repository", "version", "file", "sha256", "module"}, name
        assert re.fullmatch(r"[0-9a-f]{64}", one["sha256"]) and one["id"].isdigit(), name
