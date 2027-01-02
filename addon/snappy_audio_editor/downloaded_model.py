"""A model that few need: it is fetched at its first use and then stays. Pure: no Anki."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future, wait
from pathlib import Path

from .engine_install import PAUSES, InstallError, Pack, StoppedError, install_file, is_whole

FAILED_SECONDS = 60.0
logger = logging.getLogger(__name__)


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
        to go on: the next use needs it. Without ``again``, what has just failed is not tried anew: a thousand notes
        would each wait for it."""
        if self.ready():
            return
        with self._lock:
            failed_now = time.monotonic() - self._failed_at < FAILED_SECONDS
            if self._work is None or (self._work.done() and (again or not failed_now)):
                self._work, self._percent = Future(), 0
                name = f"snappy-{self._name}"
                threading.Thread(target=self._fetch, args=(self._work,), name=name, daemon=True).start()
            work = self._work
        told = 0 if self.here() else -1  # they are only looked through at first: nothing to tell
        while not wait([work], 0.1).done:
            if canceled() or self._closing.is_set():
                raise StoppedError
            if self._percent != told:
                told = self._percent
                tell(told)
        work.result()

    def close(self) -> None:
        self._closing.set()

    def coming(self) -> int | None:
        """How many percent have come, while it is fetched."""
        with self._lock:
            return self._percent if self._work is not None and not self._work.done() else None

    def missing(self) -> int:
        """Bytes still to fetch."""
        return sum(pack.size for path, pack in self._files.items() if not path.is_file())

    def remove(self) -> None:
        """Its files, and what a download left of them; not while it is fetched. OSError says why not."""
        if self.coming() is not None:
            return
        self._whole = False
        for path in self._files:
            path.unlink(missing_ok=True)
            path.with_name(f"{path.name}.part").unlink(missing_ok=True)

    def _fetch(self, work: Future[None]) -> None:
        before = 0

        def percent(done: int) -> None:
            self._percent = (before + done * pack.size // 100) * 100 // self.size

        try:
            for path, pack in self._files.items():
                if not is_whole(path, pack):
                    install_file(pack, path, percent, pauses=self._pauses, stopped=self._closing.is_set)
                    logger.info("The model %s is in %s", self._name, path)
                before += pack.size
            self._whole = True
            work.set_result(None)
        except Exception as error:
            self._failed_at = time.monotonic()
            if not isinstance(error, (InstallError, StoppedError)):
                logger.exception("The model %s could not be fetched", self._name)
            work.set_exception(error)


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
