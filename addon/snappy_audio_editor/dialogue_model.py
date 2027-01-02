"""Dialogue's model (SPEC C79): 81 MB that few need, so it is fetched at the first use and then stays. Pure: no Anki."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .downloaded_model import DownloadedModel
from .engine_install import PAUSES, Pack, Texts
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


def steps_with_it(params: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for step in params.get("steps", []) if step.get("algorithm") == "dialogue"]


class DialogueModel(DownloadedModel):
    def __init__(self, folder: Path, pack: Pack = MODEL, *, pauses: Sequence[float] = PAUSES) -> None:
        super().__init__("dialogue", folder, pack, pauses=pauses)

    def into(self, params: dict[str, Any]) -> dict[str, Any]:
        """``params`` of a job, which say where the model is if the job needs it."""
        if not steps_with_it(params):
            return params
        steps = [
            {**step, "model_file": str(self.path)} if step.get("algorithm") == "dialogue" else step
            for step in params["steps"]
        ]
        return {**params, "steps": steps}


def downloading(percent: int) -> str:
    return tr("Downloading the model for Dialogue… {0}%", percent)
