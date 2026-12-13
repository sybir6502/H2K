"""Odwzorowanie bitów na symbole (Gray) i miękkie demapowanie (max-log).

Konwencja LLR: wartość dodatnia oznacza bit 0. Skala LLR jest dowolna
(dekoder min-sum jest na nią niewrażliwy), więc nie estymujemy wariancji szumu;
zakładamy szum biały w paśmie, a wagą wiarygodności jest |H|^2.
"""

from __future__ import annotations

import numpy as np

_S2 = np.sqrt(2.0)
_S10 = np.sqrt(10.0)


def _pam4(b_sign: np.ndarray, b_mag: np.ndarray) -> np.ndarray:
    # Gray: 00 -> +1, 01 -> +3, 10 -> -1, 11 -> -3
    return (1 - 2 * b_sign) * (1 + 2 * b_mag)


def map_bits(bits: np.ndarray, bps: int) -> np.ndarray:
    b = bits.reshape(-1, bps).astype(np.int8)
    if bps == 1:
        return (1 - 2 * b[:, 0]).astype(complex)
    if bps == 2:
        return ((1 - 2 * b[:, 0]) + 1j * (1 - 2 * b[:, 1])) / _S2
    if bps == 4:
        return (_pam4(b[:, 0], b[:, 1]) + 1j * _pam4(b[:, 2], b[:, 3])) / _S10
    raise ValueError(f"nieobsługiwana modulacja: {bps} bit/symbol")


def _pam4_llr(x: np.ndarray):
    l0 = np.where(np.abs(x) <= 2, x, 2 * (x - np.sign(x)))
    l1 = 2 - np.abs(x)
    return l0, l1


def demap(y: np.ndarray, h: np.ndarray, bps: int) -> np.ndarray:
    """y: odebrane symbole, h: estymata kanału. Zwraca LLR (len(y) * bps,)."""
    w = np.abs(h) ** 2
    z = y / np.where(w > 0, h, 1)
    if bps == 1:
        return (w * z.real)[:, None].reshape(-1)
    if bps == 2:
        return np.column_stack([w * z.real, w * z.imag]).reshape(-1)
    if bps == 4:
        i0, i1 = _pam4_llr(z.real * _S10)
        q0, q1 = _pam4_llr(z.imag * _S10)
        return np.column_stack([w * i0, w * i1, w * q0, w * q1]).reshape(-1)
    raise ValueError(f"nieobsługiwana modulacja: {bps} bit/symbol")
