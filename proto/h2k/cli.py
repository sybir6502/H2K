"""Wiersz poleceń prototypu: symulacja, nadawanie do WAV, odbiór z WAV.

    python -m h2k sim --sl 3 --channel moderate --snr -2:16:2
    python -m h2k tx --sl 3 --text "CQ CQ de SP5XYZ" --out burst.wav
    python -m h2k rx burst.wav
"""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

from .channel import PRESETS, apply_channel
from .modem import demodulate, modulate
from .profile import FC, FS, K0, NFFT, PAYLOAD_BYTES, SPEED_LEVELS


def _snr_range(spec: str) -> list[float]:
    if ":" in spec:
        a, b, step = (float(x) for x in spec.split(":"))
        return list(np.arange(a, b + step / 2, step))
    return [float(x) for x in spec.split(",")]


def cmd_sim(args) -> None:
    rng = np.random.default_rng(args.seed)
    sls = [int(x) for x in args.sl.split(",")]
    print(f"kanał={args.channel} cfo={args.cfo} Hz bloków/burst={args.blocks} "
          f"burstów/punkt={args.bursts}")
    print(f"{'SL':>3} {'SNR':>6} {'wykr%':>6} {'nagł%':>6} {'BLER':>7} {'netto bit/s':>12} {'SNR est':>8}")
    for sl in sls:
        lvl = SPEED_LEVELS[sl]
        for snr in _snr_range(args.snr):
            det = hdr = ok_blocks = 0
            airtime = 0.0
            est = []
            for _ in range(args.bursts):
                pl = [bytes(rng.integers(0, 256, PAYLOAD_BYTES, dtype=np.uint8))
                      for _ in range(args.blocks)]
                a = modulate(pl, sl)
                p = float(np.mean(a ** 2))
                lead = int(rng.integers(800, 4000))
                x = np.concatenate([np.zeros(lead), a, np.zeros(3000)])
                cfo = rng.uniform(-args.cfo, args.cfo) if args.cfo else 0.0
                y = apply_channel(x, args.channel, snr, cfo, p, rng)
                airtime += len(a) / FS
                r = demodulate(y, cfo_max=max(100.0, args.cfo + 20))
                if r is None or abs(r.start - lead) > 40:
                    continue
                det += 1
                est.append(r.snr_db)
                if not r.header_ok:
                    continue
                hdr += 1
                ok_blocks += sum(1 for b, q in zip(r.blocks, pl) if b == q)
            n = args.bursts
            bler = 1 - ok_blocks / (n * args.blocks)
            rate = ok_blocks * PAYLOAD_BYTES * 8 / airtime
            print(f"{sl:>3} {snr:>6.1f} {100 * det / n:>6.0f} {100 * hdr / n:>6.0f} "
                  f"{bler:>7.3f} {rate:>12.0f} {np.nanmean(est) if est else float('nan'):>8.1f}"
                  f"   {lvl.name}")
            sys.stdout.flush()


def _read_payload(args) -> bytes:
    if args.file:
        with open(args.file, "rb") as f:
            return f.read()
    return (args.text or "").encode("utf-8")


def cmd_tx(args) -> None:
    data = _read_payload(args)
    blocks = [data[i:i + PAYLOAD_BYTES] for i in range(0, len(data), PAYLOAD_BYTES)]
    if len(blocks) > 63:
        sys.exit("za dużo danych na jeden burst (maks. 63 bloki)")
    a = modulate(blocks, args.sl)
    pad = np.zeros(int(0.5 * FS))
    out = np.concatenate([pad, a, pad])
    wavfile.write(args.out, FS, (out * 32767 * args.level).astype(np.int16))
    print(f"{args.out}: SL {args.sl} ({SPEED_LEVELS[args.sl].name}), {len(blocks)} bloków, "
          f"burst {len(a) / FS:.2f} s")


def _print_profile(db: np.ndarray, group: int = 4) -> None:
    """Charakterystyka toru (nadajnik + radio + kanał) na nośnych, grupami po 4."""
    print("charakterystyka toru [dB wzgl. maks.]:")
    for g in range(0, len(db), group):
        k = np.arange(g, min(g + group, len(db)))
        f0 = FC + (K0 + k[0]) * FS / NFFT
        f1 = FC + (K0 + k[-1]) * FS / NFFT
        v = 10 * np.log10(np.mean(10 ** (db[k] / 10)))
        bar = "#" * max(0, int(round(30 + v)))
        print(f"  {f0:6.0f}-{f1:6.0f} Hz {v:6.1f} {bar}")


def cmd_rx(args) -> None:
    rate, x = wavfile.read(args.wav)
    if x.ndim > 1:
        x = x[:, 0]
    x = x.astype(float)
    if np.issubdtype(x.dtype, np.integer) or np.max(np.abs(x)) > 2:
        x /= 32768.0
    if rate != FS:
        g = np.gcd(rate, FS)
        x = resample_poly(x, FS // g, rate // g)
    t0 = time.time()
    r = demodulate(x, cfo_max=args.cfo_max)
    if r is None:
        sys.exit("nie wykryto burstu")
    print(f"burst od {r.start / FS:.3f} s, CFO {r.cfo_hz:+.1f} Hz, SNR {r.snr_db:.1f} dB, "
          f"metryka S-C {r.sc_metric:.3f}")
    if args.chan and r.carrier_db is not None:
        _print_profile(r.carrier_db)
    if not r.header_ok:
        sys.exit("błąd nagłówka (CRC)")
    good = sum(b is not None for b in r.blocks)
    print(f"SL {r.sl}, bloki {good}/{r.n_blocks} poprawne, dekodowanie {time.time() - t0:.2f} s")
    data = b"".join(b if b is not None else b"?" * PAYLOAD_BYTES for b in r.blocks).rstrip(b"\0")
    if args.out:
        with open(args.out, "wb") as f:
            f.write(data)
    else:
        print(data.decode("utf-8", errors="replace"))


def main(argv=None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="h2k", description="Prototyp modemu H2K (profil HF-W)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sim", help="symulacja BLER/przepływności w funkcji SNR")
    s.add_argument("--sl", default="3", help="poziomy prędkości, np. 2,3,6")
    s.add_argument("--snr", default="0:20:2", help="od:do:krok albo lista po przecinku [dB]")
    s.add_argument("--channel", default="awgn", choices=list(PRESETS))
    s.add_argument("--cfo", type=float, default=30.0, help="maks. losowe przesunięcie [Hz]")
    s.add_argument("--blocks", type=int, default=8)
    s.add_argument("--bursts", type=int, default=20)
    s.add_argument("--seed", type=int, default=1)
    s.set_defaults(func=cmd_sim)

    t = sub.add_parser("tx", help="zapisz burst do pliku WAV (8 kHz, 16 bit)")
    t.add_argument("--sl", type=int, default=3, choices=list(SPEED_LEVELS))
    t.add_argument("--text")
    t.add_argument("--file")
    t.add_argument("--out", required=True)
    t.add_argument("--level", type=float, default=1.0, help="mnożnik poziomu (0..1)")
    t.set_defaults(func=cmd_tx)

    r = sub.add_parser("rx", help="odbierz burst z pliku WAV")
    r.add_argument("wav")
    r.add_argument("--out", help="zapisz dane do pliku zamiast wypisywać")
    r.add_argument("--cfo-max", type=float, default=100.0,
                   help="maks. odstrojenie nadajnika [Hz] (FT-817 bez TCXO: 300)")
    r.add_argument("--chan", action="store_true",
                   help="pokaż charakterystykę toru audio na nośnych")
    r.set_defaults(func=cmd_rx)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
