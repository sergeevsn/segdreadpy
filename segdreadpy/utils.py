from __future__ import annotations

import struct
from typing import Union

Buffer = Union[bytes, bytearray, memoryview]


def hex_nibbles(buf: Buffer, pos: int, count: int) -> str:
    """Return SEG-D 1-based nibble slice as uppercase hex text."""
    view = memoryview(buf)
    chars: list[str] = []
    for nibble_index in range(pos - 1, pos - 1 + count):
        byte_value = view[nibble_index // 2]
        if nibble_index % 2 == 0:
            value = byte_value >> 4
        else:
            value = byte_value & 0x0F
        chars.append(format(value, "X"))
    return "".join(chars)


def bcd_int(buf: Buffer, pos: int, count: int) -> int:
    text = hex_nibbles(buf, pos, count)
    if not text:
        return 0
    if text[0] == "F":
        return -1
    return int(text)


def bcd_str(buf: Buffer, pos: int, count: int) -> str:
    return hex_nibbles(buf, pos, count)


def uint_item(buf: Buffer, pos: int, count: int) -> int:
    text = hex_nibbles(buf, pos, count)
    return int(text, 16) if text else 0


def sint_item(buf: Buffer, pos: int, count: int) -> int:
    value = uint_item(buf, pos, count)
    bits = count * 4
    sign_bit = 1 << (bits - 1)
    if value & sign_bit:
        return value - (1 << bits)
    return value


def float_item(buf: Buffer, pos: int, count: int) -> float:
    raw = uint_item(buf, pos, count)
    if count == 8:
        return struct.unpack(">f", raw.to_bytes(4, "big"))[0]
    if count == 16:
        return struct.unpack(">d", raw.to_bytes(8, "big"))[0]
    raise ValueError(f"Unsupported float nibble width: {count}")


def ascii_item(buf: Buffer, pos: int, count: int) -> str:
    raw = bytes.fromhex(hex_nibbles(buf, pos, count))
    return raw.decode("ascii", errors="replace").rstrip("\x00 ")


def sample_bits(format_code: int) -> int:
    mapping = {
        15: 20,
        22: 8,
        24: 16,
        36: 24,
        38: 32,
        42: 8,
        44: 16,
        48: 32,
        58: 32,
        8015: 20,
        8022: 8,
        8024: 16,
        8036: 24,
        8038: 32,
        8042: 8,
        8044: 16,
        8048: 32,
        8058: 32,
        8080: 64,
        9036: 24,
        9038: 32,
        9058: 32,
        9080: 64,
    }
    return mapping.get(format_code, 0)


def is_supported_format(format_code: int) -> bool:
    return sample_bits(format_code) > 0 or format_code == 200


def sample_byte_count(format_code: int, sample_count: int) -> int:
    bits = sample_bits(format_code)
    return int((sample_count * bits) / 8)
