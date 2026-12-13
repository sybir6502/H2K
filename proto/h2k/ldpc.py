"""Kody LDPC typu IRA (Irregular Repeat-Accumulate).

H = [H_s | H_p]: kolumny informacyjne H_s mają stałą wagę `dv`, wiersze mają
możliwie równą liczbę krawędzi informacyjnych (różnica najwyżej 1), a część
parzystości H_p jest dwuprzekątniowa (schodkowa), więc kodowanie to akumulacja
XOR, bez eliminacji Gaussa.

Dla każdej sprawności budowany jest osobny kod (`code_for_rate`). Punktowanie
(`tx_index`) pozostaje dostępne, ale prototyp z niego nie korzysta.

Prototyp: docelowo spec przewiduje rodzinę QC-LDPC zgodną sprawnościowo
z kodem macierzystym R = 1/4 i HARQ-IR (spec/01-phy.md §2.4).
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache

import numpy as np
import scipy.sparse as sp

_PAD_LLR = 1e30  # "zmienna" wypełniająca, zawsze znane 0
K_INFO = 1024


class IRACode:
    def __init__(self, k: int = K_INFO, m: int = K_INFO, dv: int = 3, seed: int = 0x4832):
        self.k, self.m = k, m
        self.n = k + m
        self.rate = Fraction(k, self.n)
        rng = np.random.default_rng(seed)

        n_edges = k * dv
        base, extra = divmod(n_edges, m)
        deg = np.full(m, base)
        deg[rng.choice(m, extra, replace=False)] += 1
        if deg.min() < 1:
            raise ValueError("za mało krawędzi informacyjnych na wiersz")
        row_of = np.repeat(np.arange(m), deg)
        var = np.repeat(np.arange(k), dv)
        rng.shuffle(var)
        # Usuń powtórzenia (ten sam bit dwa razy w jednym wierszu) zamianami.
        for _ in range(100000):
            key = row_of * k + var
            _, first = np.unique(key, return_index=True)
            dup = np.setdiff1d(np.arange(n_edges), first)
            if len(dup) == 0:
                break
            for i in dup:
                j = rng.integers(n_edges)
                var[i], var[j] = var[j], var[i]
        else:
            raise RuntimeError("nie udało się zbudować macierzy H")

        dmax = deg.max()
        conn = np.full((m, dmax), self.n, dtype=np.int64)  # n = zmienna wypełniająca
        starts = np.concatenate([[0], np.cumsum(deg)[:-1]])
        for i in range(m):
            conn[i, : deg[i]] = var[starts[i]: starts[i] + deg[i]]
        self.conn = conn

        prev = np.arange(m) - 1 + k
        prev[0] = self.n
        self.edges = np.column_stack([conn, np.arange(m) + k, prev])
        flat = self.edges.reshape(-1)
        self._scatter = sp.csr_matrix(
            (np.ones(flat.size), (np.arange(flat.size), flat)), shape=(flat.size, self.n + 1)
        )

    # --- kodowanie ---------------------------------------------------------

    def encode(self, info: np.ndarray) -> np.ndarray:
        """info: (B, k) bity -> słowa kodowe (B, n)."""
        info = np.atleast_2d(info).astype(np.uint8)
        ext = np.concatenate([info, np.zeros((info.shape[0], self.m + 1), np.uint8)], axis=1)
        s = ext[:, self.conn].sum(axis=2) & 1
        p = np.cumsum(s, axis=1) & 1
        return np.concatenate([info, p.astype(np.uint8)], axis=1)

    def syndrome_ok(self, cw: np.ndarray) -> np.ndarray:
        cw = np.atleast_2d(cw)
        ext = np.concatenate([cw, np.zeros((cw.shape[0], 1), cw.dtype)], axis=1)
        return ~np.any(ext[:, self.edges].sum(axis=2) & 1, axis=1)

    def tx_index(self, rate: Fraction | tuple[int, int] | None = None) -> np.ndarray:
        """Indeksy nadawanych bitów (punktowanie parzystości do zadanej sprawności)."""
        if rate is None:
            return np.arange(self.n)
        rate = Fraction(*rate) if isinstance(rate, tuple) else Fraction(rate)
        n_par = int(round(self.k / rate)) - self.k
        if not 0 < n_par <= self.m:
            raise ValueError(f"nieobsługiwana sprawność {rate}")
        par = np.round(np.linspace(0, self.m - 1, n_par)).astype(int)
        return np.concatenate([np.arange(self.k), self.k + par])

    # --- dekodowanie -------------------------------------------------------

    def decode(self, llr: np.ndarray, iters: int = 50, alpha: float = 0.8):
        """Znormalizowany min-sum. llr: (B, n), dodatnie = bit 0.

        Zwraca (bity informacyjne (B, k), maska słów spełniających wszystkie kontrole).
        """
        llr = np.atleast_2d(np.asarray(llr, dtype=np.float64))
        B = llr.shape[0]
        L = np.concatenate([llr, np.full((B, 1), _PAD_LLR)], axis=1)
        E = self.edges
        c2v = np.zeros((B,) + E.shape)
        tot = L.copy()
        pos = np.arange(E.shape[1])[None, None, :]
        hard = (tot[:, : self.n] < 0).astype(np.uint8)
        ok = self.syndrome_ok(hard)
        for _ in range(iters):
            if ok.all():
                break
            v2c = tot[:, E] - c2v
            sign = np.where(v2c < 0, -1.0, 1.0)
            sprod = np.prod(sign, axis=2, keepdims=True)
            a = np.abs(v2c)
            imin = np.argmin(a, axis=2)[..., None]
            min1 = np.take_along_axis(a, imin, axis=2)
            np.put_along_axis(a, imin, np.inf, axis=2)
            min2 = np.min(a, axis=2, keepdims=True)
            c2v = sprod * sign * np.where(pos == imin, min2, min1) * alpha
            tot = L + c2v.reshape(B, -1) @ self._scatter
            hard = (tot[:, : self.n] < 0).astype(np.uint8)
            ok = self.syndrome_ok(hard)
        return hard[:, : self.k], ok


# sprawność -> (liczba bitów parzystości m, waga kolumn informacyjnych dv)
_DESIGNS = {
    (1, 4): (3 * K_INFO, 6),
    (1, 2): (K_INFO, 3),
    (2, 3): (K_INFO // 2, 3),
    (3, 4): (342, 3),
    (5, 6): (205, 3),
}


@lru_cache(maxsize=None)
def code_for_rate(rate: tuple[int, int]) -> IRACode:
    m, dv = _DESIGNS[rate]
    return IRACode(K_INFO, m, dv, seed=0x4832 + rate[0] * 16 + rate[1])


CODE = code_for_rate((1, 2))
