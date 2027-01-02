"""The models that write speech down, fetched at their first use: TinyASR's, one for each group of languages, and the
large ones that the user may choose for a language. Pure: no Anki."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from .downloaded_model import DownloadedModel, Together
from .engine_install import PAUSES, InstallError, Pack, Texts, unpack_libraries
from .l10n import tr, tr_later

if TYPE_CHECKING:
    from .contracts import SpeechModel

TABLE = Path(__file__).with_name("speech_models.json")
LARGE = Path(__file__).with_name("large_speech_models.json")
TINY = "tinyasr"
CHOSEN = "transcribe_models"  # the setting: language code -> id of a model
ON_CARD = "transcribe_on_card"  # the setting: the large models work on the graphics card
TEXTS = Texts(
    tr_later("The model for recognition could not be downloaded: {0}"), tr_later("The downloaded file is damaged.")
)

# How Japanese kanji are read: MeCab's IPADIC in the form of vibrato, which the engine reads it with.
DICTIONARY = Pack(
    "https://github.com/daac-tools/vibrato/releases/download/v0.5.0/ipadic-mecab-2_7_0.tar.xz",
    7_704_680,
    "4764f983b7c3a9e1cb6a5ee945e00558efd812980e0dad61224f63ee3b0475d9",
    b"\xfd7zXZ\x00",
    unpacked=0,
    texts=TEXTS,
)
_IN_DICTIONARY = "ipadic-mecab-2_7_0/system.dic.zst"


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
    card: tuple[Pack, ...] = ()  # its encoder for the graphics card, the file that is loaded first


class Plugin(NamedTuple):
    """What lets the engine work on the graphics card: a wheel of onnxruntime's, and the libraries in it, the plugin
    itself first."""

    pack: Pack
    libraries: tuple[str, ...]


class Offer(NamedTuple):
    """A model that knows a language. ``errors``: of 100 words (or characters, where words have no spaces)."""

    id: str
    name: str
    model: DownloadedModel | Together
    errors: float | None


class Listener(NamedTuple):
    """What writes a language down: the engine's name of the kind, the file, and what it calls the language. ``card``:
    the encoder and the plugin, to work on the graphics card."""

    engine: SpeechModel
    model: DownloadedModel | Together
    language: str
    card: tuple[Path, Unpacked] | None = None


class Unpacked(NamedTuple):
    """The libraries of the plugin, beside its wheel."""

    wheel: Path
    names: Sequence[str]

    def library(self) -> Path:
        """Unpacks them first if they are not there. OSError or InstallError: that failed."""
        return unpack_libraries(self.wheel, self.names)


def large_models(table: Path = LARGE) -> list[LargeModel]:
    """``scripts/large_speech_models.py`` writes the table, from fixed states of the models' repositories."""
    told = json.loads(table.read_text(encoding="utf-8"))
    return [
        LargeModel(
            each["id"],
            each["name"],
            each["engine"],
            each["languages"],
            tuple(_plain(each["from"] + file["file"], file) for file in each["files"]),
            tuple(_plain(each["from"] + file["file"], file) for file in each["card"]),
        )
        for each in told["models"]
    ]


def card_plugin(target: str, table: Path = LARGE) -> Plugin | None:
    """``target``: as the engine's packs are named, such as x86_64-linux."""
    told = json.loads(table.read_text(encoding="utf-8"))["plugins"].get(target)
    return None if told is None else Plugin(_plain(told["url"], told), tuple(told["libraries"]))


def _plain(url: str, file: dict[str, Any]) -> Pack:
    """A file that stays as it is."""
    return Pack(url, file["size"], file["sha256"], bytes.fromhex(file["starts"]), unpacked=0, texts=TEXTS)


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
        plugin: Plugin | None = None,
        dictionary: Pack = DICTIONARY,
        pauses: Sequence[float] = PAUSES,
    ) -> None:
        self._folder, self._pauses = folder, pauses
        self._models = models()
        self._apart = apart()
        self._dictionary = dictionary
        self._large = large()
        every = [model.languages for model in (*self._models, *self._large)]
        self._languages = sorted({language for languages in every for language in languages})
        self._plugin = plugin
        self.card_failed = ""  # why, since Anki's start: then the processor does it
        self._files: dict[str, DownloadedModel] = {}

    def languages(self) -> list[str]:
        """Each once, in the order of the alphabet."""
        return list(self._languages)

    def listener(self, language: str, config: Mapping[str, Any]) -> Listener:
        """The model the user chose for ``language``, or else TinyASR's, or the smallest that knows it."""
        wanted = chosen_model(config, language)
        large = [model for model in self._large if language in model.languages]
        model = next((model for model in large if model.id == wanted), None)
        if model is None and large and not any(language in tiny.languages for tiny in self._models):
            model = min(large, key=lambda each: self._folder_of(each).size)
        if model is not None:
            on_card = config.get(ON_CARD) is True and not self.card_failed
            files, card = self._whole(model, on_card=on_card)
            return Listener(model.engine, files, model.languages[language], card)
        return Listener(TINY, self.model(language), language)

    def asked(self, listener: Listener) -> dict[str, Any]:
        """What the engine is told, once the model is there. Unpacks the plugin the first time (20 MB)."""
        told: dict[str, Any] = {"model": listener.engine, "language": listener.language}
        if listener.card is not None:
            encoder, plugin = listener.card
            try:
                told["card"] = {"library": str(plugin.library()), "encoder": str(encoder)}
            except (OSError, InstallError) as error:
                self.card_failed = str(error)
        return told

    def has_card_plugin(self) -> bool:
        return self._plugin is not None

    def offers(self, language: str, *, on_card: bool = False) -> list[Offer]:
        """The models that know ``language``, the small one first; ``on_card``: with what the graphics card needs."""
        known = scores().get(language, {})
        found = []
        if any(language in model.languages for model in self._models):
            found.append(Offer(TINY, "TinyASR", self.model(language), known.get(TINY)))
        for model in self._large:
            if language in model.languages:
                files, _ = self._whole(model, on_card=on_card)
                found.append(Offer(model.id, model.name, files, known.get(model.id)))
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

    def dictionary(self) -> DownloadedModel:
        """How Japanese kanji are read (8 MB)."""
        return self._file(self._dictionary)

    def asked_for_readings(self, text: str) -> dict[str, Any]:
        """What the engine is told, once the dictionary is there. Unpacks it the first time."""
        return {"text": text, "dictionary": str(unpack_dictionary(self.dictionary().path))}

    def close(self) -> None:
        for file in self._files.values():
            file.close()

    def _whole(self, model: LargeModel, *, on_card: bool) -> tuple[Together, tuple[Path, Unpacked] | None]:
        """All that a large model needs."""
        files = self._folder_of(model)
        if not model.card:
            return Together(files, its_own=()), None
        key = f"{model.id}/card"
        if key not in self._files:
            self._files[key] = DownloadedModel("recognition", files.path / "card", model.card, pauses=self._pauses)
        half = self._files[key]
        if not on_card or self._plugin is None:
            return Together(files, its_own=[half]), None
        wheel = self._file(self._plugin.pack)
        card = half.path / model.card[0].url.rpartition("/")[2], Unpacked(wheel.path, self._plugin.libraries)
        return Together(files, half, wheel, its_own=[half]), card

    def _folder_of(self, model: LargeModel) -> DownloadedModel:
        if model.id not in self._files:
            folder = self._folder / model.id
            self._files[model.id] = DownloadedModel("recognition", folder, model.packs, pauses=self._pauses)
        return self._files[model.id]

    def _file(self, pack: Pack) -> DownloadedModel:
        if pack.url not in self._files:
            self._files[pack.url] = DownloadedModel("recognition", self._folder, pack, pauses=self._pauses)
        return self._files[pack.url]


def unpack_dictionary(archive: Path) -> Path:
    """The dictionary out of its archive, unless it is there already. OSError or InstallError: that failed."""
    import lzma  # not at Anki's start (P8)
    import tarfile

    file = archive.with_name(archive.name.partition(".")[0]).with_suffix(".dic.zst")
    if file.is_file():
        return file
    try:
        with tarfile.open(archive, "r:xz") as packed:
            content = packed.extractfile(_IN_DICTIONARY)
            assert content is not None  # it is a file
            part = file.with_name(f"{file.name}.part")
            part.write_bytes(content.read())
    except (tarfile.TarError, lzma.LZMAError, EOFError, KeyError) as error:
        raise InstallError(TEXTS.damaged()) from error
    os.replace(part, file)
    return file


def at_clip(clip: Path, model: DownloadedModel | Together) -> dict[str, Any]:
    """For the engine's methods that listen."""
    return {"path": str(clip), "model_file": str(model.path)}


def downloading(percent: int, size: int = 0) -> str:
    """``size`` in bytes: a large one says how large it is."""
    if size < 100_000_000:
        return tr("Downloading the model for recognition… {0}%", percent)
    return tr("Downloading the model for recognition ({0} MB)… {1}%", round(size / 1e6), percent)
