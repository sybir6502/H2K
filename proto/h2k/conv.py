"""Kod splotowy K = 7, R = 1/2 (wielomiany 171, 133 oktalnie) z dekoderem Viterbiego.

Używany do nagłówka PHY (spec/01-phy.md §2.2). Koder jest zakończony
(6 zer na końcu), więc dekoder kończy ścieżkę w stanie 0.
"""

from __future__ import annotations

import numpy as np

K = 7
G = (0o171, 0o133)
NSTATES = 1 << (K - 1)


def _parity(x: int) -> int:
    return bin(x).count("1") & 1


# Stan = ostatnie K-1 bitów wejściowych (najnowszy na najstarszej pozycji).
_NEXT = np.zeros((NSTATES, 2), dtype=np.int64)
_OUT = np.zeros((NSTATES, 2, 2), dtype=np.int8)
for _s in range(NSTATES):
    for _b in range(2):
        _reg = (_b << (K - 1)) | _s
        _NEXT[_s, _b] = _reg >> 1
        _OUT[_s, _b] = [_parity(_reg & g) for g in G]


def encode(bits: np.ndarray) -> np.ndarray:
    s = 0
    out = []
    for b in np.concatenate([bits.astype(int), np.zeros(K - 1, int)]):
        out.extend(_OUT[s, b])
        s = _NEXT[s, b]
    return np.array(out, dtype=np.uint8)


def decode(llr: np.ndarray, n_bits: int) -> np.ndarray:
    """Miękki Viterbi. llr: (2 * (n_bits + K - 1),), dodatnie = bit 0."""
    steps = n_bits + K - 1
    llr = np.asarray(llr, dtype=float).reshape(steps, 2)
    metric = np.full(NSTATES, -np.inf)
    metric[0] = 0.0
    sign = 1.0 - 2.0 * _OUT  # (S, 2 wejścia, 2 wyjścia): +1 dla bitu 0
    prev_state = np.zeros((steps, NSTATES), dtype=np.int64)
    prev_bit = np.zeros((steps, NSTATES), dtype=np.int8)
    src = np.repeat(np.arange(NSTATES), 2)
    inp = np.tile([0, 1], NSTATES)
    dst = _NEXT[src, inp]
    for t in range(steps):
        bm = (sign[src, inp] * llr[t]).sum(axis=1)
        cand = metric[src] + bm
        if t >= n_bits:
            cand = np.where(inp == 0, cand, -np.inf)  # ogon: same zera
        new = np.full(NSTATES, -np.inf)
        order = np.argsort(cand)  # większe wartości nadpisują mniejsze
        new[dst[order]] = cand[order]
        best_src = np.full(NSTATES, 0)
        best_src[dst[order]] = src[order]
        best_inp = np.zeros(NSTATES, dtype=np.int8)
        best_inp[dst[order]] = inp[order]
        prev_state[t], prev_bit[t], metric = best_src, best_inp, new
    s = 0
    bits = np.zeros(steps, dtype=np.uint8)
    for t in range(steps - 1, -1, -1):
        bits[t] = prev_bit[t, s]
        s = prev_state[t, s]
    return bits[:n_bits]
