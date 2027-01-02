"""The models that write speech down, fetched at their first use: TinyASR's, one for each group of languages, and the
large ones that the user may choose for a language. Pure: no Anki."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from .downloaded_model import DownloadedModel
from .engine_install import PAUSES, Pack, Texts
from .l10n import tr, tr_later

if TYPE_CHECKING:
    from .contracts import SpeechModel

TABLE = Path(__file__).with_name("speech_models.json")
LARGE = Path(__file__).with_name("large_speech_models.json")
TINY = "tinyasr"
CHOSEN = "transcribe_models"  # the setting: language code -> id of a model
TEXTS = Texts(
    tr_later("The model for recognition could not be downloaded: {0}"), tr_later("The downloaded file is damaged.")
)


class TinyModel(NamedTuple):
    """One file of TinyASR: all it knows, as its own codes say it."""

    languages: tuple[str, ...]
    pack: Pack


def tiny_models(table: Path = TABLE) -> list[TinyModel]:
    """``scripts/speech_models.py`` writes the table, from a fixed state of TinyASR's repository."""
    told = json.loads(table.read_text(encoding="utf-8"))
    return [TinyModel(tuple(each["languages"]), _pack(told["from"], each)) for each in told["models"]]


class LargeModel(NamedTuple):
    id: str
    name: str
    engine: SpeechModel
    languages: dict[str, str]  # our code -> the model's own
    packs: tuple[Pack, ...]


class Offer(NamedTuple):
    """A model that knows a language. ``errors``: of 100 words (or characters, where words have no spaces)."""

    id: str
    name: str
    model: DownloadedModel
    errors: float | None


class Listener(NamedTuple):
    """What writes a language down: the engine's name of the kind, the file, and what it calls the language."""

    engine: SpeechModel
    model: DownloadedModel
    language: str


def large_models(table: Path = LARGE) -> list[LargeModel]:
    """``scripts/large_speech_models.py`` writes the table, from fixed states of the models' repositories."""
    told = json.loads(table.read_text(encoding="utf-8"))
    return [
        LargeModel(
            each["id"],
            each["name"],
            each["engine"],
            each["languages"],
            tuple(
                Pack(
                    each["from"] + file["file"],
                    file["size"],
                    file["sha256"],
                    bytes.fromhex(file["starts"]),
                    unpacked=0,
                    texts=TEXTS,
                )
                for file in each["files"]
            ),
        )
        for each in told["models"]
    ]


def scores(table: Path = LARGE) -> dict[str, dict[str, float]]:
    """Language code -> id of a model -> wrong words of 100, in Google's FLEURS."""
    found: dict[str, dict[str, float]] = json.loads(table.read_text(encoding="utf-8"))["scores"]
    return found


def counted_by_character(language: str, table: Path = LARGE) -> bool:
    return language in json.loads(table.read_text(encoding="utf-8"))["by_character"]


def chosen_model(config: Mapping[str, Any], language: str) -> str:
    chosen = config.get(CHOSEN)
    wanted = chosen.get(language) if isinstance(chosen, dict) else None
    return wanted if isinstance(wanted, str) else TINY


def tinylid(table: Path = TABLE) -> Pack:
    told = json.loads(table.read_text(encoding="utf-8"))
    return _pack(told["from"], told["languages"])


def _pack(home: str, file: dict[str, Any]) -> Pack:
    return Pack(home + file["file"], file["size"], file["sha256"], b"\x1f\x8b", unpacked=0, texts=TEXTS)


class SpeechModels:
    def __init__(
        self,
        folder: Path,
        models: Callable[[], list[TinyModel]] = tiny_models,
        apart: Callable[[], Pack] = tinylid,
        large: Callable[[], list[LargeModel]] = large_models,
        *,
        pauses: Sequence[float] = PAUSES,
    ) -> None:
        self._folder, self._pauses = folder, pauses
        self._models = models()
        self._apart = apart()
        self._large = large()
        self._files: dict[str, DownloadedModel] = {}

    def languages(self) -> list[str]:
        """Each once, in the order of the alphabet."""
        models = [model.languages for model in (*self._models, *self._large)]
        return sorted({language for languages in models for language in languages})

    def listener(self, language: str, config: Mapping[str, Any]) -> Listener:
        """The model the user chose for ``language``, or else TinyASR's, or the smallest that knows it."""
        wanted = chosen_model(config, language)
        large = [model for model in self._large if language in model.languages]
        model = next((model for model in large if model.id == wanted), None)
        if model is None and large and not any(language in tiny.languages for tiny in self._models):
            model = min(large, key=lambda each: self._folder_of(each).size)
        if model is not None:
            return Listener(model.engine, self._folder_of(model), model.languages[language])
        return Listener(TINY, self.model(language), language)

    def offers(self, language: str) -> list[Offer]:
        """The models that know ``language``, the small one first."""
        known = scores().get(language, {})
        found = []
        if any(language in model.languages for model in self._models):
            found.append(Offer(TINY, "TinyASR", self.model(language), known.get(TINY)))
        for model in self._large:
            if language in model.languages:
                found.append(Offer(model.id, model.name, self._folder_of(model), known.get(model.id)))
        return found

    def model(self, language: str) -> DownloadedModel:
        """The file that knows ``language``; if several do: one that is here already, then one for it alone, then
        the one with the most languages (Uzbek's hears English worse than the others). KeyError if none does."""
        fitting = sorted(
            (model for model in self._models if language in model.languages),
            key=lambda model: (len(model.languages) > 1, -len(model.languages)),
        )
        if not fitting:
            raise KeyError(language)
        files = [self._file(model.pack) for model in fitting]
        return next((file for file in files if file.path.is_file()), files[0])

    def telling_languages_apart(self) -> DownloadedModel:
        """A small one (4 MB) that hears which language is spoken, for all of them."""
        return self._file(self._apart)

    def close(self) -> None:
        for file in self._files.values():
            file.close()

    def _folder_of(self, model: LargeModel) -> DownloadedModel:
        if model.id not in self._files:
            folder = self._folder / model.id
            self._files[model.id] = DownloadedModel("recognition", folder, model.packs, pauses=self._pauses)
        return self._files[model.id]

    def _file(self, pack: Pack) -> DownloadedModel:
        if pack.url not in self._files:
            self._files[pack.url] = DownloadedModel("recognition", self._folder, pack, pauses=self._pauses)
        return self._files[pack.url]


def downloading(percent: int, size: int = 0) -> str:
    """``size`` in bytes: a large one says how large it is."""
    if size < 100_000_000:
        return tr("Downloading the model for recognition… {0}%", percent)
    return tr("Downloading the model for recognition ({0} MB)… {1}%", round(size / 1e6), percent)
