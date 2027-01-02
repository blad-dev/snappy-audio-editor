"""The models of recognition: which file knows a language. How one is fetched: test_dialogue_model."""

from __future__ import annotations

import hashlib
import random
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from snappy_audio_editor import downloaded_model
from snappy_audio_editor.engine_install import InstallError, Pack
from snappy_audio_editor.speech_models import (
    TEXTS,
    LargeModel,
    Listener,
    Plugin,
    SpeechModels,
    TinyModel,
    Unpacked,
    card_plugin,
    counted_by_character,
    downloading,
    large_models,
    scores,
    tiny_models,
)

if TYPE_CHECKING:
    from snappy_audio_editor.contracts import SpeechModel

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

    def large() -> list[LargeModel]:
        kinds: tuple[tuple[str, SpeechModel, dict[str, str]], ...] = (
            ("parakeet", "parakeet", {"de": "de", "mt": "mt"}),
            ("nano", "cohere", {"de": "de", "zh-Hans": "zh"}),
        )
        pack = Pack("", len(DATA), hashlib.sha256(DATA).hexdigest(), starts=DATA[:4], unpacked=0, texts=TEXTS)
        return [
            LargeModel(
                name,
                name.title(),
                engine,
                codes,
                tuple(pack._replace(url=f"{server.url}/{name}/{part}") for part in ("vocab.txt", "encoder.onnx")),
                (pack._replace(url=f"{server.url}/{name}/half.onnx"),),
            )
            for name, engine, codes in kinds
        ]

    return SpeechModels(tmp_path / "models", known, large=large, pauses=(0.0,))


def test_every_language_has_its_file(server, models) -> None:
    assert models.languages() == ["de", "en", "es", "fa", "fr", "it", "mt", "pt", "zh-Hans"]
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


def test_on_the_graphics_card_a_model_needs_more_and_gives_all_of_it_back(server, models, tmp_path) -> None:
    with zipfile.ZipFile(tmp_path / "plugin.whl", "w") as made:
        made.writestr("ep/plugin.so", b"library")
        made.writestr("ep/compiler.dll", b"beside it")
        made.writestr("ep/preview/core.dll", b"not wanted")
    wheel = (tmp_path / "plugin.whl").read_bytes()
    served = FakeServer(file(wheel))
    pack = Pack(f"{served.url}/plugin.whl", len(wheel), hashlib.sha256(wheel).hexdigest(), unpacked=0, texts=TEXTS)
    models._plugin = Plugin(pack, ("ep/plugin.so", "ep/compiler.dll"))
    chosen = {"transcribe_models": {"de": "nano"}}
    plain = models.listener("de", chosen)
    assert plain.card is None and plain.model.size == 2 * len(DATA)
    plain.model.ensure()
    listener = models.listener("de", {**chosen, "transcribe_on_card": True})
    assert listener.model.size == 3 * len(DATA) + len(wheel)
    assert not listener.model.here() and listener.model.missing() == len(DATA) + len(wheel)
    told = list[int]()
    listener.model.ensure(told.append)
    served.close()
    assert listener.model.ready() and told == sorted(told)
    asked = models.asked(listener)
    library = Path(asked["card"]["library"])
    assert library.read_bytes() == b"library" and library.with_name("compiler.dll").read_bytes() == b"beside it"
    assert sorted(path.name for path in library.parent.iterdir()) == ["compiler.dll", "plugin.so"]
    assert Path(asked["card"]["encoder"]) == listener.model.path / "card" / "half.onnx"
    assert models.listener("fr", {**chosen, "transcribe_on_card": True}).card is None, "the small models have no use"

    models.card_failed = "no card"
    assert models.listener("de", {**chosen, "transcribe_on_card": True}).card is None
    plain.model.remove()
    assert not any(path.is_file() for path in listener.model.path.rglob("*")), "1 GB would stay behind unseen"


def test_a_plugin_that_cannot_be_unpacked_leaves_the_work_to_the_processor(models, tmp_path) -> None:
    (tmp_path / "broken.whl").write_bytes(b"no zip")
    listener = Listener("cohere", models.model("de"), "de", (Path("half"), Unpacked(tmp_path / "broken.whl", ("a",))))
    assert models.asked(listener) == {"model": "cohere", "language": "de"}
    assert models.card_failed


def test_every_system_has_its_plugin() -> None:
    for target, library in {
        "x86_64-linux": "libonnxruntime_providers_webgpu.so",
        "x86_64-win32": "onnxruntime_providers_webgpu.dll",
        "x86_64-darwin": "libonnxruntime_providers_webgpu.dylib",
        "aarch64-darwin": "libonnxruntime_providers_webgpu.dylib",
    }.items():
        plugin = card_plugin(target)
        assert plugin is not None and plugin.libraries[0] == f"onnxruntime_ep_webgpu/{library}"
    assert card_plugin("riscv64-linux") is None
    assert all(model.card[0].url.endswith("/encoder-model.fp16.onnx") for model in large_models())


def test_what_the_user_reads_meanwhile() -> None:
    assert downloading(12) == "Downloading the model for recognition… 12%"
    assert downloading(12, 660_000_000) == "Downloading the model for recognition (660 MB)… 12%"


def test_the_chosen_model_writes_a_language_down(models) -> None:
    assert models.listener("de", {}).engine == "tinyasr"
    assert models.listener("de", {"transcribe_models": {"de": "gone", "fr": "nano"}}).engine == "tinyasr"
    chosen = {"transcribe_models": {"de": "nano", "fr": "nano"}}
    engine, model, language, _ = models.listener("de", chosen)
    assert (engine, model.path.name, language) == ("cohere", "nano", "de")
    assert models.listener("fr", chosen).engine == "tinyasr", "that model does not know French"
    assert models.listener("zh-Hans", {})[::2] == ("cohere", "zh"), "no small one knows it"


def test_a_model_of_several_files_comes_whole_goes_on_and_goes_away(server, models) -> None:
    offered = {offer.id: offer.model for offer in models.offers("de")}
    assert list(offered) == ["tinyasr", "parakeet", "nano"]
    model, told = offered["parakeet"], list[int]()
    assert not model.here() and not model.ready() and model.size == 2 * len(DATA)
    model.path.mkdir(parents=True)
    (model.path / "vocab.txt").write_bytes(DATA)
    model.ensure(told.append)
    assert model.here() and model.ready() and len(server.asked) == 1, "what was there is not fetched again"
    assert told == sorted(told) and all(0 <= percent <= 100 for percent in told)
    assert sorted(path.name for path in model.path.iterdir()) == ["encoder.onnx", "vocab.txt"]
    model.remove()
    assert not model.here() and not model.ready() and not list(model.path.iterdir())
    model.ensure()
    assert model.ready() and len(server.asked) == 3


def test_looking_through_an_installed_model_is_no_download(models, monkeypatch) -> None:
    """Reading 2 GB takes seconds: "Downloading… 0%" stood there meanwhile, at the first use of each session."""
    models.offers("de")[1].model.ensure()
    again, told = models.offers("de")[1].model, list[int]()
    again._whole = False  # as in the next session
    read = downloaded_model.is_whole
    monkeypatch.setattr(downloaded_model, "is_whole", lambda *file: (time.sleep(0.2), read(*file))[1])
    again.ensure(told.append)
    assert again.ready() and told == []


def test_the_table_of_the_large_ones_is_whole() -> None:
    models = large_models()
    assert [model.id for model in models] == ["parakeet", "cohere-nano", "cohere"]
    known = {code for model in tiny_models() for code in model.languages}
    for model in models:
        assert model.engine in ("parakeet", "cohere") and set(model.languages) <= known | {"mt"}
        assert all(
            len(pack.starts) == 4 and pack.url.startswith("https://") and len(pack.sha256) == 64 for pack in model.packs
        )
        assert 400_000_000 < sum(pack.size for pack in model.packs) < 2_500_000_000
        # Maltese, and nothing else, has no figure.
        assert {code for code in model.languages if model.id not in scores().get(code, {})} <= {"mt"}
    assert scores()["de"]["cohere"] < scores()["de"]["tinyasr"]
    assert counted_by_character("ja") and not counted_by_character("de")
