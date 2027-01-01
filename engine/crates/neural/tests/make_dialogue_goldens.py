"""Makes goldens/dialogue.wav with the program of Anki Audio Quick Editor 2.0: python make_dialogue_goldens.py <its package
folder anki_audio_quick_editor, or a folder with its session.py and extract.py> <onnxruntime library> <model>"""

import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent / "goldens"
sys.path.insert(0, sys.argv[1])
from extract import _extract  # noqa: E402
from session import BanditSession  # noqa: E402

with wave.open(str(HERE / "deep_filter_in.wav")) as file:
    speech = np.frombuffer(file.readframes(file.getnframes()), "<i2")
clip = np.resize(speech, 420_001).astype(np.float32) / 32768
made = _extract(BanditSession(Path(sys.argv[2]), Path(sys.argv[3])), clip)
made = np.round(np.clip(made, -1, 1) * 32767).astype("<i2")
with wave.open(str(HERE / "dialogue.wav"), "wb") as file:
    file.setnchannels(1), file.setsampwidth(2), file.setframerate(48_000)
    file.writeframes(np.concatenate([made[at : at + 20_000] for at in (0, 340_000, 400_001)]).tobytes())
