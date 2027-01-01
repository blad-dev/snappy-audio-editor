"""Write tests/goldens/dereverb_*.f64: a made voice in a made room, and what WPE in NumPy makes of it, for
tests/dereverb.rs.

WPE after Nakatani et al. 2010, written down here as plainly as it goes, once more and apart from src/dereverb.rs. This is
what the owner heard in the comparison of 2027-01-01. Run from the repository root:

    .venv/bin/python engine/crates/ops/tests/make_dereverb_goldens.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

GOLDENS = Path(__file__).resolve().parent / "goldens"
RATE = 8000


def stft(x: np.ndarray, size: int, hop: int, window: np.ndarray) -> np.ndarray:
    x = np.pad(x, (size, size + hop))
    count = 1 + (len(x) - size) // hop
    return np.fft.rfft(np.stack([x[i * hop : i * hop + size] * window for i in range(count)]), axis=1)


def istft(spectra: np.ndarray, size: int, hop: int, window: np.ndarray, length: int) -> np.ndarray:
    sound, weight = np.zeros(size + hop * (len(spectra) - 1)), np.zeros(size + hop * (len(spectra) - 1))
    for i, frame in enumerate(np.fft.irfft(spectra, size, axis=1)):
        sound[i * hop : i * hop + size] += frame * window
        weight[i * hop : i * hop + size] += window * window
    return (sound / np.maximum(weight, 1e-8))[size : size + length]


def wpe(x: np.ndarray, rate: int, taps: int = 10, delay: int = 3, rounds: int = 3) -> np.ndarray:
    size = int(rate * 0.032) // 4 * 4
    hop = size // 4
    window = np.hanning(size + 1)[:-1]
    spectra = stft(x, size, hop, window)
    clean = spectra.copy()
    frames = len(spectra)
    for band in range(spectra.shape[1]):
        y = spectra[:, band]
        past = np.zeros((taps, frames), complex)
        for k in range(taps):
            past[k, delay + k :] = y[: frames - delay - k]
        out = y
        for _ in range(rounds):
            power = np.convolve(np.abs(out) ** 2, np.ones(3) / 3, "same")
            weight = 1 / np.maximum(power, 1e-10 * max(power.max(), 1e-20) + 1e-20)
            matrix = (past * weight) @ past.conj().T
            matrix += np.eye(taps) * (1e-10 * np.trace(matrix).real / taps + 1e-20)
            out = y - np.linalg.solve(matrix, (past * weight) @ y.conj()).conj() @ past
        clean[:, band] = out
    return istft(clean, size, hop, window, len(x))


def voice(seconds: float) -> np.ndarray:
    """Syllables: a gliding tone with overtones and a little breath, and pauses between them."""
    random = np.random.default_rng(7)
    t = np.arange(round(seconds * RATE)) / RATE
    phase = 2 * np.pi * np.cumsum(140 + 30 * np.sin(2 * np.pi * 1.3 * t)) / RATE
    tone = sum(np.sin(n * phase) / n for n in range(1, 12)) + 0.05 * random.standard_normal(len(t))
    return 0.15 * tone * np.maximum(0, np.sin(2 * np.pi * 2.9 * t)) ** 0.5


def room(seconds: float) -> np.ndarray:
    """An impulse response: the direct sound, then echo that fades by 60 dB in ``seconds``."""
    random = np.random.default_rng(8)
    t = np.arange(round(seconds * RATE)) / RATE
    response = 0.12 * random.standard_normal(len(t)) * 10 ** (-3 * t / seconds)
    response[: round(0.01 * RATE)] = 0
    response[0] = 1
    return response


def main() -> None:
    dry = voice(1.5)
    echo = np.convolve(dry, room(0.6))[: len(dry)]
    for name, samples in {"dry": dry, "echo": echo, "clean": wpe(echo, RATE)}.items():
        samples.astype("<f8").tofile(GOLDENS / f"dereverb_{name}.f64")


if __name__ == "__main__":
    main()
