"""The models of recognition: which file knows a language. How one is fetched: test_dialogue_model."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Iterator
from pathlib import Path

import pytest
from snappy_audio_editor.engine_install import InstallError, Pack
from snappy_audio_editor.speech_models import TEXTS, SpeechModels, TinyModel, downloading, tiny_models

from tests.fake_server import FakeServer, file, use_proxy

DATA = b"\x1f\x8b" + random.Random(3).randbytes(50_000)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeServer]:
    use_proxy(monkeypatch, None)
    served = FakeServer(file(DATA))
    yield served
    served.close()


@pytest.fixture
def models(server: FakeServer, tmp_path: Path) -> SpeechModels:
    def known() -> list[TinyModel]:
        sha = hashlib.sha256(DATA).hexdigest()
        return [
            TinyModel(
                tuple(name.split("-")),
                Pack(f"{server.url}/{name}.tzf.gz", len(DATA), sha, starts=b"\x1f\x8b", unpacked=0, texts=TEXTS),
            )
            for name in ("en-fa", "en-es-it-pt", "fa", "fr-de")
        ]

    return SpeechModels(tmp_path / "models", known, pauses=(0.0,))


def test_every_language_has_its_file(server, models) -> None:
    assert models.languages() == ["de", "en", "es", "fa", "fr", "it", "pt"]
    german = models.model("de")
    assert german.path.name == "fr-de.tzf.gz"
    german.ensure()
    assert german.path.read_bytes() == DATA
    assert models.model("fr") is german and models.model("fr").ready()
    assert len(server.asked) == 1


def test_of_several_the_best_is_fetched_but_what_is_here_already_is_used(models) -> None:
    assert models.model("fa").path.name == "fa.tzf.gz"
    english = models.model("en")
    assert english.path.name == "en-es-it-pt.tzf.gz"
    here = english.path.with_name("en-fa.tzf.gz")
    here.parent.mkdir()
    here.write_bytes(DATA)
    assert models.model("en").path == here


def test_an_unknown_language_is_an_error(models) -> None:
    with pytest.raises(KeyError):
        models.model("tlh")


def test_a_failure_says_what_was_fetched(server, models) -> None:
    server.close()
    with pytest.raises(InstallError, match=r"^The model for recognition could not be downloaded: "):
        models.model("de").ensure()


def test_the_table_is_whole() -> None:
    models = tiny_models()
    assert {"de", "en", "ja", "ja-Hira", "ru", "zh-Hans", "ko", "vi"} <= {code for m in models for code in m.languages}
    for model in models:
        assert model.languages and model.pack.url.startswith("https://") and model.pack.url.endswith(".tzf.gz")
        assert 20_000_000 < model.pack.size < 60_000_000 and len(model.pack.sha256) == 64
    assert len({model.pack.url for model in models}) == len(models)


def test_what_the_user_reads_meanwhile() -> None:
    assert downloading(12) == "Downloading the model for recognition… 12%"
