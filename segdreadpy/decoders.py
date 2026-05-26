from __future__ import annotations

import math

import numpy as np

from .exceptions import UnsupportedFormatError


def decode_samples(format_code: int, data: bytes | memoryview, count: int, multiplier_power: float = 0.0) -> np.ndarray:
    """Decode SEG-D sample bytes to a numpy array.

    `multiplier_power` is the channel-set MP descale factor. libSegD applies it
    as `sample * 2**MP` after format conversion.
    """
    raw = memoryview(data)
    decoder = _DECODERS.get(format_code)
    if decoder is None:
        raise UnsupportedFormatError(f"Sample format {format_code:04d} is not implemented")
    samples = decoder(raw, count)
    if multiplier_power:
        samples = samples * np.float32(math.pow(2.0, multiplier_power))
    return samples


def _decode_8015(raw: memoryview, count: int) -> np.ndarray:
    out = np.empty(count, dtype=np.float32)
    offset = 0
    written = 0
    while written < count:
        if offset + 10 > len(raw):
            raise ValueError("Not enough bytes for 8015 samples")
        exponents = int.from_bytes(raw[offset : offset + 2], "big", signed=False)
        offset += 2
        for shift in (12, 8, 4, 0):
            if written >= count:
                break
            exponent = ((exponents >> shift) & 0x0F) - 15
            fraction = int.from_bytes(raw[offset : offset + 2], "big", signed=True)
            offset += 2
            if fraction < 0:
                fraction = -(~fraction)
            out[written] = math.ldexp(float(fraction), exponent)
            written += 1
    return out


def _decode_8022(raw: memoryview, count: int) -> np.ndarray:
    values = np.frombuffer(raw[:count], dtype=np.uint8).astype(np.int16)
    exponent = ((values >> 3) & 14) - 4
    fraction = values & 15
    fraction = np.where(values & 128, -(15 ^ fraction), fraction)
    return np.ldexp(fraction.astype(np.float32), exponent)


def _decode_8024(raw: memoryview, count: int) -> np.ndarray:
    values = np.frombuffer(raw[: count * 2], dtype=">u2").astype(np.int32)
    exponent = ((values >> 11) & 14) - 12
    fraction = values & 4095
    fraction = np.where(values & 32768, -(4095 ^ fraction), fraction)
    return np.ldexp(fraction.astype(np.float32), exponent)


def _decode_int24(raw: memoryview, count: int, byteorder: str) -> np.ndarray:
    bytes_array = np.frombuffer(raw[: count * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
    if byteorder == "big":
        values = (bytes_array[:, 0] << 16) | (bytes_array[:, 1] << 8) | bytes_array[:, 2]
    else:
        values = (bytes_array[:, 2] << 16) | (bytes_array[:, 1] << 8) | bytes_array[:, 0]
    values = np.where(values & 0x800000, values - 0x1000000, values)
    return values.astype(np.float32)


def _decode_8036(raw: memoryview, count: int) -> np.ndarray:
    return _decode_int24(raw, count, "big")


def _decode_9036(raw: memoryview, count: int) -> np.ndarray:
    return _decode_int24(raw, count, "little")


def _decode_8038(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 4], dtype=">i4").astype(np.float32)


def _decode_9038(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 4], dtype="<i4").astype(np.float32)


def _decode_8042(raw: memoryview, count: int) -> np.ndarray:
    values = np.frombuffer(raw[:count], dtype=np.uint8).astype(np.int16)
    exponent = ((values >> 3) & 12) - 5
    fraction = values & 31
    fraction = np.where(values & 128, -fraction, fraction)
    return np.ldexp(fraction.astype(np.float32), exponent)


def _decode_8044(raw: memoryview, count: int) -> np.ndarray:
    values = np.frombuffer(raw[: count * 2], dtype=">u2").astype(np.int32)
    exponent = ((values >> 11) & 12) - 13
    fraction = values & 8191
    fraction = np.where(values & 32768, -fraction, fraction)
    return np.ldexp(fraction.astype(np.float32), exponent)


def _decode_8048(raw: memoryview, count: int) -> np.ndarray:
    first = np.frombuffer(raw[: count * 4], dtype=">u2")[0::2].astype(np.int64)
    second = np.frombuffer(raw[: count * 4], dtype=">u2")[1::2].astype(np.int64)
    exponent = ((first >> 6) & 508) - (24 + 256)
    fraction = ((first & 255) << 16) | (second & 65535)
    fraction = np.where(first & 32768, -fraction, fraction)
    return np.ldexp(fraction.astype(np.float32), exponent)


def _decode_8058(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 4], dtype=">f4").astype(np.float32)


def _decode_9058(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 4], dtype="<f4").astype(np.float32)


def _decode_8080(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 8], dtype=">f8").astype(np.float64)


def _decode_9080(raw: memoryview, count: int) -> np.ndarray:
    return np.frombuffer(raw[: count * 8], dtype="<f8").astype(np.float64)


_DECODERS = {
    8015: _decode_8015,
    8022: _decode_8022,
    8024: _decode_8024,
    8036: _decode_8036,
    8038: _decode_8038,
    8042: _decode_8042,
    8044: _decode_8044,
    8048: _decode_8048,
    8058: _decode_8058,
    8080: _decode_8080,
    9036: _decode_9036,
    9038: _decode_9038,
    9058: _decode_9058,
    9080: _decode_9080,
}
