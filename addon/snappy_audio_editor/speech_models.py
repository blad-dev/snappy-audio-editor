"""The models that write speech down: one for each group of languages, fetched at its first use. Pure: no Anki."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from .downloaded_model import DownloadedModel
from .engine_install import PAUSES, Pack, Texts
from .l10n import tr, tr_later

TABLE = Path(__file__).with_name("speech_models.json")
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
        *,
        pauses: Sequence[float] = PAUSES,
    ) -> None:
        self._folder, self._pauses = folder, pauses
        self._models = models()
        self._apart = apart()
        self._files: dict[str, DownloadedModel] = {}

    def languages(self) -> list[str]:
        """Each once, in the order of the alphabet."""
        return sorted({language for model in self._models for language in model.languages})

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

    def _file(self, pack: Pack) -> DownloadedModel:
        if pack.url not in self._files:
            self._files[pack.url] = DownloadedModel("recognition", self._folder, pack, pauses=self._pauses)
        return self._files[pack.url]


def downloading(percent: int) -> str:
    return tr("Downloading the model for recognition… {0}%", percent)
