"""Elementy wspólne: CRC-16 i kodowanie znaku wywoławczego (spec/00-przeglad.md)."""

from __future__ import annotations

import numpy as np

_CRC_TABLE = []
for _i in range(256):
    _c = _i << 8
    for _ in range(8):
        _c = ((_c << 1) ^ 0x1021) if _c & 0x8000 else (_c << 1)
    _CRC_TABLE.append(_c & 0xFFFF)


def crc16(data: bytes) -> int:
    """CRC-16/IBM-3740 (poly 0x1021, init 0xFFFF). crc16(b"123456789") == 0x29B1."""
    crc = 0xFFFF
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC_TABLE[((crc >> 8) ^ b) & 0xFF]
    return crc


def bytes_to_bits(data: bytes) -> np.ndarray:
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8))


def bits_to_bytes(bits: np.ndarray) -> bytes:
    return np.packbits(bits.astype(np.uint8)).tobytes()


CALL_ALPHABET = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/"


def call_encode(s: str) -> bytes:
    s = s.upper()
    if len(s) > 9 or any(ch not in CALL_ALPHABET[1:] for ch in s):
        raise ValueError(f"nieprawidłowy znak: {s!r}")
    v = 0
    for ch in s.ljust(9):
        v = v * 40 + CALL_ALPHABET.index(ch)
    return v.to_bytes(6, "big")


def call_decode(b: bytes) -> str:
    v = int.from_bytes(b, "big")
    out = []
    for _ in range(9):
        v, r = divmod(v, 40)
        out.append(CALL_ALPHABET[r])
    return "".join(reversed(out)).rstrip()
