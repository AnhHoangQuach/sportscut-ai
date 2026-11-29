"""Hann-window band-share maths shared by scoreboard and audio_cues."""

from __future__ import annotations

import numpy as np

from sportscut.media import SAMPLE_RATE

WINDOW = SAMPLE_RATE // 10
CHUNK = 600


def band_share(samples: np.ndarray, low: float, high: float) -> np.ndarray:
    """Return the fraction of Hann-windowed power inside a frequency band."""
    count = len(samples) // WINDOW
    if count == 0:
        return np.empty(0, dtype=np.float64)
    frames = samples[: count * WINDOW].reshape(count, WINDOW)
    hann = np.hanning(WINDOW)
    frequencies = np.fft.rfftfreq(WINDOW, 1 / SAMPLE_RATE)
    selected = (low <= frequencies) & (frequencies <= high)
    shares = np.empty(count, dtype=np.float64)
    for first in range(0, count, CHUNK):
        stop = min(first + CHUNK, count)
        spectrum = np.fft.rfft(frames[first:stop] * hann, axis=1)
        power = np.abs(spectrum) ** 2
        total = power.sum(axis=1)
        shares[first:stop] = np.divide(
            power[:, selected].sum(axis=1),
            total,
            out=np.zeros(stop - first, dtype=np.float64),
            where=total != 0,
        )
    return shares
