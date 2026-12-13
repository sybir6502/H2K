"""Parametry profilu HF-W (spec/01-phy.md §1, §3) w wersji prototypowej."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FS = 8000            # częstotliwość próbkowania [Hz]
NFFT = 256           # odstęp nośnych 31,25 Hz, Tu = 32 ms
NCP = 32             # 4 ms
NSYM = NFFT + NCP    # 36 ms
FC = 1500.0          # środek pasma audio [Hz]
NCAR = 72            # nośne k = 0..71 -> kosze FFT K0 + k
K0 = -NCAR // 2
BINS = (K0 + np.arange(NCAR)) % NFFT

P1_REPS = 4          # powtórzenia symbolu Schmidla-Coxa
P1_HALF = NFFT // 2
HDR_SYMS = 8         # symbole nagłówka PHY (prototyp: kod powtórzeniowy)
PILOT_BOOST = 10 ** (2.5 / 20)
TIMING_BACKOFF = NCP // 2  # okno FFT zaczyna się w połowie CP

BLOCK_BYTES = 128            # blok danych razem z CRC-16
PAYLOAD_BYTES = BLOCK_BYTES - 2
MAX_BLOCKS = 63


@dataclass(frozen=True)
class SpeedLevel:
    sl: int
    bits: int                 # bity na symbol modulacji
    rate: tuple[int, int]     # sprawność kodu LDPC
    rep: int = 1              # powtórzenie całego strumienia
    name: str = ""


SPEED_LEVELS = {
    1: SpeedLevel(1, 1, (1, 4), 2, "BPSK R1/4 x2"),
    2: SpeedLevel(2, 1, (1, 2), 1, "BPSK R1/2"),
    3: SpeedLevel(3, 2, (1, 2), 1, "QPSK R1/2"),
    4: SpeedLevel(4, 2, (2, 3), 1, "QPSK R2/3"),
    6: SpeedLevel(6, 4, (2, 3), 1, "16QAM R2/3"),
    7: SpeedLevel(7, 4, (5, 6), 1, "16QAM R5/6"),
}


def pilot_mask(s: int) -> np.ndarray:
    """Piloty rozproszone co 6. nośna (przesunięcie 2 na symbol) + skrajne ciągłe."""
    k = np.arange(NCAR)
    m = (k % 6) == 2 * (s % 3)
    m[0] = m[-1] = True
    return m


def data_mask(s: int) -> np.ndarray:
    return ~pilot_mask(s)


def data_res(s: int) -> int:
    return int(data_mask(s).sum())


def _bpsk(seed: int, n: int) -> np.ndarray:
    return 1.0 - 2.0 * np.random.default_rng(seed).integers(0, 2, n)


def _qpsk(seed: int, n: int) -> np.ndarray:
    b = np.random.default_rng(seed).integers(0, 2, (n, 2))
    return ((1 - 2 * b[:, 0]) + 1j * (1 - 2 * b[:, 1])) / np.sqrt(2)


PILOT_VALUES = PILOT_BOOST * _bpsk(0x50494C, NCAR)
# P1: tylko parzyste kosze FFT -> dwie identyczne połówki w czasie.
P1_VALUES = np.where(BINS % 2 == 0, _qpsk(0x5031, NCAR) * np.sqrt(2), 0)
P2_VALUES = _qpsk(0x5032, NCAR)


def symbols_for_bits(n_bits: int, bits_per_sym: int) -> int:
    """Liczba symboli OFDM danych potrzebna na n_bits (po nagłówku)."""
    s, cap = 0, 0
    while cap < n_bits:
        cap += data_res(HDR_SYMS + s) * bits_per_sym
        s += 1
    return s
