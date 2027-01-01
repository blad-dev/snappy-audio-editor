"""Dialogue's model (SPEC C76): 81 MB that few need, so it is fetched at the first use and then stays. Pure: no Anki."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future, wait
from pathlib import Path
from typing import Any

from .engine_install import PAUSES, InstallError, Pack, StoppedError, Texts, install_file, is_whole
from .l10n import tr, tr_later

MODEL = Pack(
    "https://huggingface.co/rostrumstudios/bandit-v2/resolve/45ebc82c605dd67b730a357ff0917cf1add6e2a6/bandit_v2_speech.onnx",
    80_780_627,
    "33a0c717281c33d582a6d958da12c7e50aa2a91281f0e8e525784b236bf509fb",
    starts=b"\x08\x08\x12\x07",
    unpacked=0,
    texts=Texts(
        tr_later("The model for Dialogue could not be downloaded: {0}"), tr_later("The downloaded file is damaged.")
    ),
)
FAILED_SECONDS = 60.0
logger = logging.getLogger(__name__)


def steps_with_it(params: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for step in params.get("steps", []) if step.get("algorithm") == "dialogue"]


class DialogueModel:
    def __init__(self, folder: Path, pack: Pack = MODEL, *, pauses: Sequence[float] = PAUSES) -> None:
        self.path = folder / pack.url.rpartition("/")[2]
        self._pack, self._pauses = pack, pauses
        self._whole = False  # seen to be what it should be, in this session
        self._percent = 0
        self._failed_at = float("-inf")
        self._lock = threading.Lock()
        self._work: Future[None] | None = None
        self._closing = threading.Event()

    def ready(self) -> bool:
        return self._whole and self.path.is_file()

    def check(self) -> bool:
        """Whether the model is there, without fetching it; on a worker thread, as it reads all of it once."""
        self._whole = self.ready() or is_whole(self.path, self._pack)
        return self._whole

    def into(self, params: dict[str, Any]) -> dict[str, Any]:
        """``params`` of a job, which say where the model is if the job needs it."""
        if not steps_with_it(params):
            return params
        steps = [
            {**step, "model_file": str(self.path)} if step.get("algorithm") == "dialogue" else step
            for step in params["steps"]
        ]
        return {**params, "steps": steps}

    def ensure(
        self,
        tell: Callable[[int], None] = lambda _: None,
        canceled: Callable[[], bool] = lambda: False,
        *,
        again: bool = True,
    ) -> None:
        """Wait until the model is there, and fetch it if it is not; ``tell`` hears how many percent have come. On a
        worker thread only. InstallError says why not. Whoever goes away meanwhile (StoppedError) leaves the download
        to go on: the next edit needs it. Without ``again``, what has just failed is not tried anew: a thousand notes
        would each wait for it."""
        if self.ready():
            return
        with self._lock:
            failed_now = time.monotonic() - self._failed_at < FAILED_SECONDS
            if self._work is None or (self._work.done() and (again or not failed_now)):
                self._work = Future()
                threading.Thread(target=self._fetch, args=(self._work,), name="snappy-dialogue", daemon=True).start()
            work = self._work
        told = -1
        while not wait([work], 0.1).done:
            if canceled() or self._closing.is_set():
                raise StoppedError
            if self._percent != told:
                told = self._percent
                tell(told)
        work.result()

    def close(self) -> None:
        self._closing.set()

    def _fetch(self, work: Future[None]) -> None:
        def percent(done: int) -> None:
            self._percent = done

        try:
            if not is_whole(self.path, self._pack):
                install_file(self._pack, self.path, percent, pauses=self._pauses, stopped=self._closing.is_set)
                logger.info("Dialogue's model is in %s", self.path)
            self._whole = True
            work.set_result(None)
        except Exception as error:
            self._failed_at = time.monotonic()
            if not isinstance(error, (InstallError, StoppedError)):
                logger.exception("Dialogue's model could not be fetched")
            work.set_exception(error)


def downloading(percent: int) -> str:
    return tr("Downloading the model for Dialogue… {0}%", percent)
