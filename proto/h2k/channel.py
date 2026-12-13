"""Symulator kanału: AWGN, przesunięcie częstotliwości, model Wattersona (KF).

Model Wattersona: dwie ścieżki o równej mocy, każda z niezależnym zanikiem
Rayleigha o gaussowskim widmie Dopplera. Rozmycie Dopplera podane jak w
zaleceniach CCIR/ITU-R F.1487 (= 2 sigma widma).
"""

from __future__ import annotations

import numpy as np
from scipy.signal import hilbert

from .profile import FS

# nazwa: (opóźnienie drugiej ścieżki [ms], rozmycie Dopplera [Hz])
PRESETS = {
    "awgn": None,
    "good": (0.5, 0.1),
    "moderate": (1.0, 0.5),
    "poor": (2.0, 1.0),
    "flutter": (0.5, 10.0),
}

OCCUPIED_BW = 2250.0


def add_awgn(audio: np.ndarray, snr_db: float, sig_power: float,
             rng: np.random.Generator, bw: float = OCCUPIED_BW) -> np.ndarray:
    """Szum biały 0..FS/2; SNR liczony w paśmie `bw` względem mocy sygnału `sig_power`."""
    noise_in_bw = sig_power / 10 ** (snr_db / 10)
    sigma2 = noise_in_bw * (FS / 2) / bw
    return audio + rng.normal(0, np.sqrt(sigma2), len(audio))


def freq_shift(audio: np.ndarray, hz: float) -> np.ndarray:
    if hz == 0:
        return audio
    n = np.arange(len(audio))
    return np.real(hilbert(audio) * np.exp(2j * np.pi * hz * n / FS))


def _fading_tap(n: int, spread_hz: float, rng: np.random.Generator) -> np.ndarray:
    fs_t = max(50.0, 8 * spread_hz)
    dur = n / FS
    L = int(np.ceil(max(dur, 120.0) * fs_t))
    w = rng.normal(size=L) + 1j * rng.normal(size=L)
    f = np.fft.fftfreq(L, 1 / fs_t)
    sigma = spread_hz / 2
    g = np.fft.ifft(np.fft.fft(w) * np.exp(-f ** 2 / (4 * sigma ** 2)))
    g /= np.sqrt(np.mean(np.abs(g) ** 2))
    t_in = np.arange(L) / fs_t
    t = np.arange(n) / FS
    return np.interp(t, t_in, g.real) + 1j * np.interp(t, t_in, g.imag)


def watterson(audio: np.ndarray, delay_ms: float, spread_hz: float,
              rng: np.random.Generator) -> np.ndarray:
    a = hilbert(audio)
    d = int(round(delay_ms * 1e-3 * FS))
    out = _fading_tap(len(a), spread_hz, rng) * a
    delayed = np.concatenate([np.zeros(d, complex), a[:len(a) - d]])
    out += _fading_tap(len(a), spread_hz, rng) * delayed
    return np.real(out) / np.sqrt(2)


def apply_channel(audio: np.ndarray, preset: str, snr_db: float, cfo_hz: float,
                  sig_power: float, rng: np.random.Generator) -> np.ndarray:
    x = audio
    p = PRESETS[preset]
    if p is not None:
        x = watterson(x, p[0], p[1], rng)
    x = freq_shift(x, cfo_hz)
    return add_awgn(x, snr_db, sig_power, rng)
