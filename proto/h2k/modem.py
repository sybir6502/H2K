"""Nadajnik i odbiornik burstu HF-W (prototyp spec/01-phy.md).

Burst: preambuła (4 x P1 + P2) | nagłówek PHY (8 symboli) | symbole danych.

Uproszczenia względem specyfikacji:
- nagłówek: 16 bitów + CRC-16, kod splotowy K=7 R1/2 powtórzony na 8 symbolach;
- brak LCB (bloki L2 trafiają bezpośrednio do bloków danych);
- osobny kod LDPC IRA dla każdej sprawności, bez HARQ-IR;
- jeden burst na bufor audio (brak pracy strumieniowej).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from functools import lru_cache

import numpy as np
from scipy.signal import firwin

from . import conv
from .common import bits_to_bytes, bytes_to_bits, crc16
from .ldpc import code_for_rate
from .mapping import demap, map_bits
from .profile import (
    BINS, FC, FS, HDR_SYMS, MAX_BLOCKS, NCAR, NCP, NFFT, NSYM, P1_HALF,
    P1_REPS, P1_VALUES, P2_VALUES, PAYLOAD_BYTES, PILOT_VALUES, SPEED_LEVELS,
    TIMING_BACKOFF, data_mask, pilot_mask, symbols_for_bits,
)

TX_RMS = 0.15
SC_WINDOW = (P1_REPS - 1) * NFFT - P1_HALF  # okno korelacji Schmidla-Coxa
SC_THRESHOLD = 0.01


# --- elementy wspólne ------------------------------------------------------

def _ofdm(X: np.ndarray) -> np.ndarray:
    """X: (S, NCAR) -> próbki zespolone z CP (S * NSYM)."""
    F = np.zeros((X.shape[0], NFFT), dtype=complex)
    F[:, BINS] = X
    t = np.fft.ifft(F, axis=1) * np.sqrt(NFFT)
    return np.concatenate([t[:, -NCP:], t], axis=1).reshape(-1)


def _p1_time() -> np.ndarray:
    F = np.zeros(NFFT, dtype=complex)
    F[BINS] = P1_VALUES
    return np.fft.ifft(F) * np.sqrt(NFFT)


def _p2_time() -> np.ndarray:
    F = np.zeros(NFFT, dtype=complex)
    F[BINS] = P2_VALUES
    return np.fft.ifft(F) * np.sqrt(NFFT)


P1_TIME = _p1_time()
P2_TIME = _p2_time()
PREAMBLE_LEN = P1_REPS * NFFT + NSYM


def _interleaver(n: int) -> np.ndarray:
    return np.random.default_rng(n).permutation(n)


def _header_bits(sl: int, n_blocks: int) -> np.ndarray:
    word = (sl << 11) | (n_blocks << 5)  # sl:5 n_blocks:6 lcb_len:2 lcb_code:1 res:2
    raw = word.to_bytes(2, "big")
    return bytes_to_bits(raw + crc16(raw).to_bytes(2, "big"))


def _parse_header(bits: np.ndarray):
    b = bits_to_bytes(bits)
    if crc16(b[:2]) != int.from_bytes(b[2:], "big"):
        return None
    word = int.from_bytes(b[:2], "big")
    return word >> 11, (word >> 5) & 0x3F


HDR_CODED = 2 * (32 + conv.K - 1)  # 32 bity nagłówka -> 76 bitów kodu splotowego


def _header_positions() -> np.ndarray:
    """Dla kolejnych RE danych w symbolach nagłówka: indeks bitu nagłówka."""
    n = sum(int(data_mask(s).sum()) for s in range(HDR_SYMS))
    return np.arange(n) % HDR_CODED


def burst_layout(sl: int, n_blocks: int):
    lvl = SPEED_LEVELS[sl]
    n_tx = code_for_rate(lvl.rate).n
    n_bits = n_blocks * n_tx * lvl.rep
    n_data_syms = symbols_for_bits(n_bits, lvl.bits) if n_bits else 0
    return lvl, n_tx, n_bits, n_data_syms


# --- nadajnik --------------------------------------------------------------

def modulate(payloads: list[bytes], sl: int) -> np.ndarray:
    """Buduje burst. payloads: do 63 bloków po maks. 126 B. Zwraca audio (float, FS)."""
    if len(payloads) > MAX_BLOCKS:
        raise ValueError("za dużo bloków")
    lvl, n_tx, n_bits, n_data_syms = burst_layout(sl, len(payloads))

    stream = np.zeros(0, dtype=np.uint8)
    if payloads:
        info = []
        for p in payloads:
            if len(p) > PAYLOAD_BYTES:
                raise ValueError(f"blok dłuższy niż {PAYLOAD_BYTES} B")
            p = p.ljust(PAYLOAD_BYTES, b"\0")
            info.append(bytes_to_bits(p + crc16(p).to_bytes(2, "big")))
        cw = code_for_rate(lvl.rate).encode(np.array(info))
        stream = np.tile(cw.reshape(-1), lvl.rep)
        stream = stream[_interleaver(len(stream))]

    n_syms = HDR_SYMS + n_data_syms
    grid = np.zeros((n_syms, NCAR), dtype=complex)

    hdr = conv.encode(_header_bits(sl, len(payloads)))
    hdr_syms = 1.0 - 2.0 * hdr[_header_positions()]
    pos = 0
    for s in range(HDR_SYMS):
        m = data_mask(s)
        grid[s, m] = hdr_syms[pos:pos + m.sum()]
        pos += m.sum()

    pad_rng = np.random.default_rng(0x504144)
    pos = 0
    for s in range(HDR_SYMS, n_syms):
        m = data_mask(s)
        need = m.sum() * lvl.bits
        chunk = stream[pos:pos + need]
        if len(chunk) < need:
            chunk = np.concatenate([chunk, pad_rng.integers(0, 2, need - len(chunk))])
        grid[s, m] = map_bits(chunk, lvl.bits)
        pos += need

    for s in range(n_syms):
        pm = pilot_mask(s)
        grid[s, pm] = PILOT_VALUES[pm]

    bb = np.concatenate([np.tile(P1_TIME, P1_REPS), _ofdm(P2_VALUES[None, :]), _ofdm(grid)])
    n = np.arange(len(bb))
    audio = np.real(bb * np.exp(2j * np.pi * FC * n / FS)) * np.sqrt(2)
    audio *= TX_RMS / np.sqrt(np.mean(audio ** 2))
    return np.clip(audio, -1.0, 1.0)


# --- odbiornik -------------------------------------------------------------

@dataclass
class RxBurst:
    start: int                 # próbka początku preambuły
    length: int                # długość burstu w próbkach
    cfo_hz: float
    snr_db: float
    sc_metric: float
    sl: int | None = None
    n_blocks: int | None = None
    blocks: list = field(default_factory=list)  # bytes lub None (błąd CRC)
    carrier_db: np.ndarray | None = None        # średnie |H|^2 na nośnych [dB wzgl. maks.]

    @property
    def header_ok(self) -> bool:
        return self.sl is not None


LPF_CUTOFF = 1350.0   # pasmo nośnych +-1125 Hz plus zapas
CFO_MAX_DEFAULT = 100.0


@lru_cache(maxsize=8)
def _lpf(cutoff: float) -> np.ndarray:
    return firwin(201, cutoff, fs=FS)


def _downconvert(audio: np.ndarray, fc: float = FC, cutoff: float = LPF_CUTOFF) -> np.ndarray:
    n = np.arange(len(audio))
    bb = audio * np.exp(-2j * np.pi * fc * n / FS) * np.sqrt(2)
    return np.convolve(bb, _lpf(float(cutoff)), mode="same")


def _schmidl_cox(r: np.ndarray):
    L, W = P1_HALF, SC_WINDOW
    prod = np.conj(r[:-L]) * r[L:]
    e1 = np.abs(r[:-L]) ** 2
    e2 = np.abs(r[L:]) ** 2
    cp = np.concatenate([[0], np.cumsum(prod)])
    c1 = np.concatenate([[0], np.cumsum(e1)])
    c2 = np.concatenate([[0], np.cumsum(e2)])
    P = cp[W:] - cp[:-W]
    R = (c1[W:] - c1[:-W]) * (c2[W:] - c2[:-W])
    metric = np.abs(P) ** 2 / (R + 1e-30)
    return P, metric


def _estimate_snr(r: np.ndarray, p1_start: int) -> float:
    """SNR w paśmie zajętym z różnicy powtórzeń P1 (po korekcji częstotliwości)."""
    a = max(p1_start, 0)
    seg = r[a:a + P1_REPS * NFFT]
    if len(seg) <= P1_HALF:
        return float("nan")
    d = seg[P1_HALF:] - seg[:-P1_HALF]
    noise = np.mean(np.abs(d) ** 2) / 2          # moc szumu w paśmie filtru (~2700 Hz)
    total = np.mean(np.abs(seg[P1_HALF:]) ** 2)
    sig = max(total - noise, 1e-15)
    return float(10 * np.log10(sig / (noise * 2250 / 2700)))


CHANEST = "adaptive"  # "adaptive" albo "linear" (do porównań)

# Siatka szerokości wygładzania: czas [symbole] x częstotliwość [nośne].
# Wybór przez walidację krzyżową leave-one-out na pilotach (błąd predykcji
# każdego pilota z pozostałych), więc dopasowuje się do Dopplera i rozmycia
# opóźnień bez ich jawnego pomiaru.
SIGMA_T = (1.5, 2.0, 3.0, 4.5, 6.0)
SIGMA_F = (0.7, 1.0, 1.5, 2.0, 3.0)
MAX_LEVERAGE = 0.95


def _ll_weights(x: np.ndarray, q: np.ndarray, sigma: float) -> np.ndarray:
    """Macierz wag regresji lokalnie liniowej z jądrem Gaussa: estymata = W @ v."""
    d = x[None, :] - q[:, None]
    w = np.exp(-0.5 * (d / sigma) ** 2)
    s0, s1, s2 = w.sum(1), (w * d).sum(1), (w * d * d).sum(1)
    det = s0 * s2 - s1 ** 2
    good = det > 1e-9 * np.maximum(s0 * s2, 1e-300)
    lin = w * (s2[:, None] - s1[:, None] * d) / np.where(good, det, 1)[:, None]
    avg = w / np.maximum(s0, 1e-300)[:, None]
    return np.where(good[:, None], lin, avg)


def _smooth_cv(Hp: np.ndarray, masks: np.ndarray, sigma_t: float, sigma_f: float):
    """Zwraca (H na całej siatce, błąd LOO na pilotach)."""
    S = Hp.shape[0]
    s_idx = np.arange(S, dtype=float)
    cols = np.where(masks.any(axis=0))[0]
    Ht = np.empty((S, len(cols)), dtype=complex)
    own_t = np.zeros((S, len(cols)))
    for j, k in enumerate(cols):
        ss = np.where(masks[:, k])[0]
        W = _ll_weights(ss.astype(float), s_idx, sigma_t)
        Ht[:, j] = W @ Hp[ss, k]
        own_t[ss, j] = W[ss, np.arange(len(ss))]
    Wf = _ll_weights(cols.astype(float), np.arange(NCAR, dtype=float), sigma_f)
    H = Ht @ Wf.T
    own_f = Wf[cols, np.arange(len(cols))]
    lev = np.zeros((S, NCAR))
    lev[:, cols] = own_t * own_f[None, :]
    h = lev[masks]
    if h.max() > MAX_LEVERAGE:
        return H, np.inf
    r = (Hp[masks] - H[masks]) / (1 - h)
    return H, float(np.mean(np.abs(r) ** 2))


def channel_estimate(Y: np.ndarray, snr_db: float | None = None) -> np.ndarray:
    """Estymata kanału z pilotów.

    "adaptive": usunięcie średniego nachylenia fazy (opóźnienia), regresja lokalnie
    liniowa w czasie i częstotliwości o szerokości wybranej walidacją krzyżową.
    "linear": interpolacja liniowa surowych pilotów.
    """
    if CHANEST == "linear":
        return _channel_estimate_linear(Y)
    S = Y.shape[0]
    masks = np.array([pilot_mask(s) for s in range(S)])
    Hp = Y / PILOT_VALUES[None, :]

    # Średnie nachylenie fazy w częstotliwości (opóźnienie kanału + przesunięcie okna
    # FFT). Liczone z sąsiednich parzystych nośnych po interpolacji w czasie: zakres
    # jednoznaczności +-pi/2 na nośną, czyli opóźnienia do ok. 8 ms.
    k_all = np.arange(NCAR)
    Hl = _channel_estimate_linear(Y)
    even = Hl[:, 0:NCAR - 1:2]
    corr = np.sum(even[:, 1:] * np.conj(even[:, :-1]))
    slope = np.angle(corr) / 2 if abs(corr) > 0 else 0.0
    rot = np.exp(-1j * slope * k_all)
    Hp = Hp * rot[None, :]

    best_H, best_cv = None, np.inf
    for st in SIGMA_T:
        for sf in SIGMA_F:
            H, cv = _smooth_cv(Hp, masks, st, sf)
            if cv < best_cv:
                best_H, best_cv = H, cv
    if best_H is None:
        return Hl
    return best_H * np.conj(rot)[None, :]


def _channel_estimate_linear(Y: np.ndarray) -> np.ndarray:
    """Interpolacja liniowa pilotów: najpierw w czasie, potem w częstotliwości."""
    S = Y.shape[0]
    masks = np.array([pilot_mask(s) for s in range(S)])
    Hp = Y / PILOT_VALUES[None, :]
    s_idx = np.arange(S)
    cols = np.where(masks.any(axis=0))[0]
    Ht = np.empty((S, len(cols)), dtype=complex)
    for j, k in enumerate(cols):
        ss = np.where(masks[:, k])[0]
        v = Hp[ss, k]
        Ht[:, j] = np.interp(s_idx, ss, v.real) + 1j * np.interp(s_idx, ss, v.imag)
    k_all = np.arange(NCAR)
    H = np.empty_like(Y)
    for s in range(S):
        H[s] = np.interp(k_all, cols, Ht[s].real) + 1j * np.interp(k_all, cols, Ht[s].imag)
    return H


def _fft_symbols(r: np.ndarray, first: int, count: int) -> np.ndarray:
    starts = first + NCP - TIMING_BACKOFF + NSYM * np.arange(count)
    idx = starts[:, None] + np.arange(NFFT)[None, :]
    return np.fft.fft(r[idx], axis=1)[:, BINS] / np.sqrt(NFFT)


def _carrier_profile(H: np.ndarray) -> np.ndarray:
    p = np.mean(np.abs(H) ** 2, axis=0)
    return 10 * np.log10(np.maximum(p, 1e-12) / p.max())


def demodulate(audio: np.ndarray, iters: int = 50,
               cfo_max: float = CFO_MAX_DEFAULT) -> RxBurst | None:
    """Wyszukuje pierwszy (najsilniejszy) burst w buforze audio i go dekoduje.

    cfo_max: maksymalne odstrojenie nadajnika względem odbiornika [Hz]. Szerszy
    zakres (np. 300 Hz dla FT-817 bez TCXO na wyższych pasmach) zwiększa nieco
    ryzyko fałszywej synchronizacji przy bardzo niskim SNR.
    """
    audio = np.asarray(audio, dtype=float)
    wide = min(LPF_CUTOFF + max(cfo_max - CFO_MAX_DEFAULT, 0.0), 0.47 * FS)
    r = _downconvert(audio, FC, wide)
    if len(r) < PREAMBLE_LEN + HDR_SYMS * NSYM:
        return None
    P, metric = _schmidl_cox(r)
    smooth = np.convolve(metric, np.ones(P1_HALF + 1) / (P1_HALF + 1), mode="same")
    nc = int(np.argmax(smooth))
    if metric[nc] < SC_THRESHOLD:
        return None
    sc_metric = float(metric[nc])
    cfo = np.angle(P[nc]) * FS / (2 * np.pi * P1_HALF)
    p1_start = nc - P1_HALF // 2

    n = np.arange(len(r))
    r = r * np.exp(-2j * np.pi * cfo * n / FS)

    # Dokładna synchronizacja: korelacja z P2, rozstrzygnięcie wielokrotności 62,5 Hz.
    # Plateau metryki S-C może się rozciągać na ciszę przed burstem (normalizacja
    # energią), więc czas wyznaczamy korelacją z P2 w szerokim oknie.
    p2_nom = p1_start + P1_REPS * NFFT + NCP
    lo = max(p2_nom - SC_WINDOW - P1_HALF, 0)
    hi = min(p2_nom + 2 * P1_HALF + NFFT, len(r))
    if hi - lo < NFFT:
        return None
    seg = r[lo:hi]
    nn = np.arange(len(seg))
    best = (-1.0, 0, 0.0)
    step = FS / P1_HALF
    kmax = max(1, int(np.ceil((cfo_max - step / 2) / step)))
    for df in step * np.arange(-kmax, kmax + 1):
        c = np.abs(np.correlate(seg * np.exp(-2j * np.pi * df * nn / FS), P2_TIME, "valid"))
        i = int(np.argmax(c))
        if c[i] > best[0]:
            best = (c[i], i, df)
    _, i, df = best
    p2_start = lo + i
    cfo += df
    # Ponowna konwersja z korekcją częstotliwości i właściwym filtrem pasma.
    r = _downconvert(audio, FC + cfo, LPF_CUTOFF)

    snr_db = _estimate_snr(r, p2_start - NCP - P1_REPS * NFFT)
    data_first = p2_start + NFFT  # początek (z CP) pierwszego symbolu nagłówka
    burst_start = p2_start - NCP - P1_REPS * NFFT
    res = RxBurst(start=burst_start, length=0, cfo_hz=float(cfo), snr_db=float(snr_db),
                  sc_metric=sc_metric)

    if data_first + HDR_SYMS * NSYM > len(r):
        return res
    Yh = _fft_symbols(r, data_first, HDR_SYMS)
    Hh = channel_estimate(Yh, snr_db)
    res.carrier_db = _carrier_profile(Hh)
    acc = np.zeros(HDR_CODED)
    pos = _header_positions()
    j = 0
    for s in range(HDR_SYMS):
        m = data_mask(s)
        v = (Yh[s, m] * np.conj(Hh[s, m])).real
        np.add.at(acc, pos[j:j + m.sum()], v)
        j += m.sum()
    hdr = _parse_header(conv.decode(acc, 32))
    if hdr is None or hdr[0] not in SPEED_LEVELS or hdr[1] > MAX_BLOCKS:
        res.length = PREAMBLE_LEN + HDR_SYMS * NSYM
        return res
    sl, nb = hdr
    res.sl, res.n_blocks = sl, nb
    lvl, n_tx, n_bits, n_data_syms = burst_layout(sl, nb)
    n_syms = HDR_SYMS + n_data_syms
    res.length = PREAMBLE_LEN + n_syms * NSYM
    if nb == 0:
        return res
    if data_first + n_syms * NSYM > len(r):
        res.blocks = [None] * nb
        return res

    Y = _fft_symbols(r, data_first, n_syms)
    H = channel_estimate(Y, snr_db)
    res.carrier_db = _carrier_profile(H)
    llr = []
    for s in range(HDR_SYMS, n_syms):
        m = data_mask(s)
        llr.append(demap(Y[s, m], H[s, m], lvl.bits))
    llr = np.concatenate(llr)[:n_bits]
    deint = np.empty(n_bits)
    deint[_interleaver(n_bits)] = llr
    deint = deint.reshape(lvl.rep, -1).sum(axis=0).reshape(nb, n_tx)
    info, _ = code_for_rate(lvl.rate).decode(deint, iters=iters)
    for row in info:
        b = bits_to_bytes(row)
        payload, crc = b[:PAYLOAD_BYTES], int.from_bytes(b[PAYLOAD_BYTES:], "big")
        res.blocks.append(payload if crc16(payload) == crc else None)
    return res
