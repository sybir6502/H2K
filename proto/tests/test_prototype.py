import numpy as np
import pytest

from h2k.channel import apply_channel
from h2k.common import call_decode, call_encode, crc16
from h2k.ldpc import CODE
from h2k.modem import demodulate, modulate
from h2k.profile import PAYLOAD_BYTES, SPEED_LEVELS


def test_crc16_check_value():
    assert crc16(b"123456789") == 0x29B1


@pytest.mark.parametrize("call", ["SP5XYZ-1", "SP5XYZ/P", "A1", "999999999"])
def test_callsign_roundtrip(call):
    assert call_decode(call_encode(call)) == call


def test_ldpc_encode_and_decode_noiseless():
    rng = np.random.default_rng(0)
    u = rng.integers(0, 2, (4, CODE.k))
    cw = CODE.encode(u)
    assert CODE.syndrome_ok(cw).all()
    for rate in [(1, 2), (2, 3), (3, 4)]:
        idx = CODE.tx_index(rate)
        llr = np.zeros((4, CODE.n))
        llr[:, idx] = 1 - 2.0 * cw[:, idx]
        d, ok = CODE.decode(llr)
        assert ok.all() and (d == u).all()


def test_ldpc_corrects_errors():
    rng = np.random.default_rng(1)
    u = rng.integers(0, 2, (8, CODE.k))
    x = 1 - 2.0 * CODE.encode(u)
    sigma = np.sqrt(1 / (2 * 0.5 * 10 ** (2.5 / 10)))  # Eb/N0 = 2,5 dB, R = 1/2
    y = x + sigma * rng.standard_normal(x.shape)
    assert (np.sign(y) != x).any()
    d, ok = CODE.decode(2 * y / sigma ** 2)
    assert ok.all() and (d == u).all()


def _payloads(rng, n):
    return [bytes(rng.integers(0, 256, PAYLOAD_BYTES, dtype=np.uint8)) for _ in range(n)]


@pytest.mark.parametrize("sl", sorted(SPEED_LEVELS))
def test_loopback_with_offsets(sl):
    rng = np.random.default_rng(sl)
    pl = _payloads(rng, 4)
    a = modulate(pl, sl)
    x = np.concatenate([np.zeros(1500), a, np.zeros(2000)])
    y = apply_channel(x, "awgn", 25.0, 41.0, float(np.mean(a ** 2)), rng)
    r = demodulate(y)
    assert r is not None and r.start == 1500
    assert abs(r.cfo_hz - 41.0) < 1.0
    assert r.sl == sl and r.blocks == pl


def test_fading_channel_mostly_decodes():
    rng = np.random.default_rng(7)
    pl = _payloads(rng, 8)
    a = modulate(pl, 3)
    x = np.concatenate([np.zeros(1000), a, np.zeros(2000)])
    y = apply_channel(x, "moderate", 22.0, -15.0, float(np.mean(a ** 2)), rng)
    r = demodulate(y)
    assert r is not None and r.header_ok
    assert sum(b == q for b, q in zip(r.blocks, pl)) >= 7


def test_header_only_burst():
    rng = np.random.default_rng(3)
    a = modulate([], 3)
    y = apply_channel(np.concatenate([np.zeros(500), a, np.zeros(500)]), "awgn", 15.0, 0.0,
                      float(np.mean(a ** 2)), rng)
    r = demodulate(y)
    assert r is not None and r.sl == 3 and r.n_blocks == 0 and r.blocks == []


def test_noise_only_is_not_decoded():
    rng = np.random.default_rng(4)
    r = demodulate(rng.normal(0, 0.1, 8000 * 3))
    assert r is None or not r.header_ok
