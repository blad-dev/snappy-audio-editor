"""A model that few need: it is fetched at its first use and then stays. Pure: no Anki."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future, wait
from pathlib import Path

from .engine_install import PAUSES, InstallError, Pack, StoppedError, install_file, is_whole
from .l10n import tr

FAILED_SECONDS = 60.0
logger = logging.getLogger(__name__)


class CanceledError(InstallError):
    """The user has stopped the download, for all who wait for it."""


class DownloadedModel:
    """``name``: of its threads, and for the log. ``path``: its file, or their folder if ``packs`` are several."""

    def __init__(
        self, name: str, folder: Path, packs: Pack | Sequence[Pack], *, pauses: Sequence[float] = PAUSES
    ) -> None:
        self._name = name
        one = isinstance(packs, Pack)
        self._files = {folder / pack.url.rpartition("/")[2]: pack for pack in ([packs] if one else packs)}
        self.path = next(iter(self._files)) if one else folder
        self.size = sum(pack.size for pack in self._files.values())
        self._pauses = pauses
        self._whole = False  # seen to be what it should be, in this session
        self._percent = 0
        self._failed_at = float("-inf")
        self._lock = threading.Lock()
        self._work: Future[None] | None = None
        self._closing = threading.Event()
        self._cancel = threading.Event()  # of the download that runs, or ran last

    def ready(self) -> bool:
        return self._whole and self.here()

    def here(self) -> bool:
        """Whether its files are there, as they look."""
        return all(path.is_file() for path in self._files)

    def check(self) -> bool:
        """Whether the model is there, without fetching it; on a worker thread, as it reads all of it once."""
        self._whole = self.ready() or (self.here() and all(is_whole(path, pack) for path, pack in self._files.items()))
        return self._whole

    def ensure(
        self,
        tell: Callable[[int], None] = lambda _: None,
        canceled: Callable[[], bool] = lambda: False,
        *,
        again: bool = True,
    ) -> None:
        """Wait until the model is there, and fetch it if it is not; ``tell`` hears how many percent have come. On a
        worker thread only. InstallError says why not. Whoever goes away meanwhile (StoppedError) leaves the download
        to go on: the next use needs it. Without ``again``, what has just failed is not tried anew, for a thousand notes
        would each wait for it, and what the user has stopped not at all."""
        if self.ready():
            return
        with self._lock:
            failed_now = time.monotonic() - self._failed_at < FAILED_SECONDS
            canceled_now = self._cancel.is_set()
            over = self._work is None or self._work.done() or canceled_now
            if self._work is None or (over and (again or not (failed_now or canceled_now))):
                last, self._work = self._work, Future()
                self._percent, self._cancel = 0, threading.Event()
                name, work = f"snappy-{self._name}", (self._work, self._cancel, last)
                threading.Thread(target=self._fetch, args=work, name=name, daemon=True).start()
            waited, cancel = self._work, self._cancel
        told = 0 if self.here() else -1  # they are only looked through at first: nothing to tell
        while not wait([waited], 0.1).done:
            if canceled() or self._closing.is_set():
                raise StoppedError
            if cancel.is_set():  # the thread may still wait for a server that says nothing
                raise CanceledError(tr("The download was stopped."))
            if self._percent != told:
                told = self._percent
                tell(told)
        waited.result()

    def cancel(self) -> None:
        """End the download, if one runs. What has come stays, and the next one goes on from there."""
        with self._lock:
            if self._work is not None and not self._work.done():
                self._cancel.set()

    def close(self) -> None:
        self._closing.set()

    def coming(self) -> int | None:
        """How many percent have come, while it is fetched."""
        with self._lock:
            runs = self._work is not None and not self._work.done() and not self._cancel.is_set()
            return self._percent if runs else None

    def missing(self) -> int:
        """Bytes still to fetch."""
        return sum(pack.size - _come(path) for path, pack in self._files.items() if not path.is_file())

    def remove(self) -> None:
        """Its files, and what a download left of them; not while it is fetched. OSError says why not."""
        if self.coming() is not None:
            return
        self._whole = False
        for path in self._files:
            path.unlink(missing_ok=True)
            _part(path).unlink(missing_ok=True)

    def _fetch(self, work: Future[None], cancel: threading.Event, last: Future[None] | None) -> None:
        before = 0
        if last is not None:
            wait([last])  # one that was canceled may still have the file

        def stopped() -> bool:
            return self._closing.is_set() or cancel.is_set()

        def percent(done: int) -> None:
            self._percent = (before + done * pack.size // 100) * 100 // self.size

        try:
            for path, pack in self._files.items():
                if not is_whole(path, pack):
                    install_file(pack, path, percent, pauses=self._pauses, stopped=stopped)
                    logger.info("The model %s is in %s", self._name, path)
                before += pack.size
            self._whole = True
            work.set_result(None)
        except StoppedError as error:
            work.set_exception(error if self._closing.is_set() else CanceledError(tr("The download was stopped.")))
        except Exception as error:
            self._failed_at = time.monotonic()
            if not isinstance(error, InstallError):
                logger.exception("The model %s could not be fetched", self._name)
            work.set_exception(error)


def _part(path: Path) -> Path:
    return path.with_name(f"{path.name}.part")


def _come(path: Path) -> int:
    """How much of it a download that has ended too early has left."""
    try:
        return _part(path).stat().st_size
    except OSError:
        return 0


class Together:
    """Several of them that one use needs, as if they were one: first the model itself, then what it needs besides.
    ``remove`` takes the model and those of ``its_own``; the others serve more than this one."""

    def __init__(self, model: DownloadedModel, *besides: DownloadedModel, its_own: Sequence[DownloadedModel]) -> None:
        self._parts = (model, *besides)
        self._its_own = (model, *its_own)
        self.path = model.path
        self.size = sum(part.size for part in self._parts)

    def ready(self) -> bool:
        return all(part.ready() for part in self._parts)

    def here(self) -> bool:
        return all(part.here() for part in self._parts)

    def missing(self) -> int:
        return sum(part.missing() for part in self._parts)

    def ensure(
        self,
        tell: Callable[[int], None] = lambda _: None,
        canceled: Callable[[], bool] = lambda: False,
        *,
        again: bool = True,
    ) -> None:
        for part in self._parts:
            part.ensure(lambda _: tell(self._percent()), canceled, again=again)

    def coming(self) -> int | None:
        return self._percent() if any(part.coming() is not None for part in self._parts) else None

    def cancel(self) -> None:
        for part in self._parts:
            part.cancel()

    def remove(self) -> None:
        if self.coming() is None:
            for part in self._its_own:
                part.remove()

    def _percent(self) -> int:
        """Of all: what is not being fetched is there or not."""
        done = 0
        for part in self._parts:
            percent = part.coming()
            done += part.size - part.missing() if percent is None else percent * part.size // 100
        return done * 100 // self.size
