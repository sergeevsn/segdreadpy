from __future__ import annotations

import mmap
from pathlib import Path
from typing import Iterator

from .exceptions import SegDFormatError, UnsupportedFormatError
from .headers import ChannelSet, GeneralHeader, TraceHeader
from .traces import Trace
from .utils import (
    bcd_int,
    bcd_str,
    float_item,
    hex_nibbles,
    is_supported_format,
    sample_bits,
    sample_byte_count,
    sint_item,
    uint_item,
)


class SegDFile:
    """Parsed SEG-D record with lazy sample decoding."""

    def __init__(
        self,
        buffer: bytes | bytearray | memoryview,
        *,
        source: str | None = None,
        headers_only: bool = False,
        _file=None,
        _mmap=None,
    ) -> None:
        self.source = source
        self._file = _file
        self._mmap = _mmap
        self._buffer = memoryview(buffer)
        self.header_offset = 0
        self.general: GeneralHeader
        self.channel_sets: list[ChannelSet] = []
        self.traces: list[Trace] = []
        self.warnings: list[str] = []
        self._parse(headers_only=headers_only)

    @classmethod
    def open(cls, path: str | Path, *, headers_only: bool = False, mmap_file: bool = True) -> "SegDFile":
        path = Path(path)
        if mmap_file:
            file_obj = path.open("rb")
            try:
                mm = mmap.mmap(file_obj.fileno(), 0, access=mmap.ACCESS_READ)
            except Exception:
                file_obj.close()
                raise
            return cls(mm, source=str(path), headers_only=headers_only, _file=file_obj, _mmap=mm)

        data = path.read_bytes()
        return cls(data, source=str(path), headers_only=headers_only)

    @classmethod
    def from_bytes(cls, data: bytes | bytearray | memoryview, *, headers_only: bool = False) -> "SegDFile":
        return cls(data, headers_only=headers_only)

    def close(self) -> None:
        if self._mmap is not None:
            self._mmap.close()
            self._mmap = None
        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self) -> "SegDFile":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def iter_traces(self) -> Iterator[Trace]:
        return iter(self.traces)

    def get_channel_set(self, scan_type_number: int, channel_set_number: int) -> ChannelSet | None:
        for channel_set in self.channel_sets:
            if (
                channel_set.scan_type_number == scan_type_number
                and channel_set.channel_set_number == channel_set_number
            ):
                return channel_set
        return None

    def _parse(self, *, headers_only: bool) -> None:
        self.header_offset = _detect_header_offset(self._buffer)
        self.general, offset = _parse_general_headers(self._buffer, self.header_offset)
        self.channel_sets, offset = _parse_channel_sets(self._buffer, offset, self.general)

        offset = _skip_optional_headers(self.general, offset)
        if headers_only:
            return

        if self.general.format_code == 200:
            raise UnsupportedFormatError("SEG-B records are recognized but not expanded yet")
        if not self.general.is_demultiplexed:
            raise UnsupportedFormatError("Multiplexed SEG-D records are recognized but not expanded yet")

        self.traces = _parse_demux_traces(self._buffer, offset, self.general, self.channel_sets, self.warnings)


def _detect_header_offset(buffer: memoryview) -> int:
    if len(buffer) < 32:
        raise SegDFormatError("Input is too short for a SEG-D general header")

    if len(buffer) >= 160 and bytes(buffer[4:8]) in {b"SD2.", b"SD3."}:
        return 128

    if len(buffer) >= 64 and bytes(buffer[:4]) == b"SS36":
        candidate = buffer[32:]
        if _looks_like_segd(candidate):
            return 32

    if not _looks_like_segd(buffer):
        raise SegDFormatError("Input does not look like a supported SEG-D record")
    return 0


def _looks_like_segd(buffer: memoryview) -> bool:
    if len(buffer) < 32:
        return False
    try:
        format_code = bcd_int(buffer, 5, 4)
    except ValueError:
        return False
    return is_supported_format(format_code)


def _parse_general_headers(buffer: memoryview, offset: int) -> tuple[GeneralHeader, int]:
    block1 = _slice(buffer, offset, 32)
    file_text = hex_nibbles(block1, 1, 4)
    file_number = -1 if file_text == "FFFF" else int(file_text)
    format_code = bcd_int(block1, 5, 4)
    bits = sample_bits(format_code)
    if bits == 0 and format_code != 200:
        raise SegDFormatError(f"Unknown SEG-D sample format {format_code:04d}")

    gh_text = hex_nibbles(block1, 23, 1)
    general_header_blocks = -1 if gh_text == "F" else bcd_int(block1, 23, 1)
    record_text = hex_nibbles(block1, 52, 3)
    record_length_ms = -1.0 if record_text == "FFF" else int(record_text) * 0.1024 * 1000

    scan_types = int(hex_nibbles(block1, 55, 2))
    cs_text = hex_nibbles(block1, 57, 2)
    channel_sets = -1 if cs_text == "FF" else int(cs_text)
    ec_text = hex_nibbles(block1, 61, 2)
    ex_text = hex_nibbles(block1, 63, 2)

    revision_major = 0
    revision_minor = 0
    extended_general_header_blocks = 0
    source_point = 0
    extra: dict[str, int] = {}

    cursor = offset + 32
    raw = bytes(block1)
    if general_header_blocks != 0:
        block2 = _slice(buffer, cursor, 32)
        raw += bytes(block2)
        revision = uint_item(block2, 21, 4)
        revision_major = revision >> 8
        revision_minor = revision & 0xFF

        if file_number < 0:
            file_number = uint_item(block2, 1, 6)
        if channel_sets < 0:
            channel_sets = uint_item(block2, 7, 4)
        if ec_text == "FF":
            ec_text = str(uint_item(block2, 11, 6 if revision_major == 3 else 4))
        if ex_text == "FF":
            ex_pos, ex_count = (55, 6) if revision_major == 3 else (15, 4)
            ex_text = str(uint_item(block2, ex_pos, ex_count))
        if record_length_ms < 0:
            r_pos, r_count = (33, 8) if revision_major == 3 else (29, 6)
            record_length_ms = float(uint_item(block2, r_pos, r_count))
        if revision_major == 3:
            extended_general_header_blocks = uint_item(block2, 45, 4)

        cursor += 32

    n_general = general_header_blocks
    if revision_major == 3 and n_general < 0:
        n_general = extended_general_header_blocks
    if n_general < 1:
        n_general = 1

    if n_general >= 3:
        block3 = _slice(buffer, cursor, 32)
        raw += bytes(block3)
        if revision_major < 3:
            source_point = uint_item(block3, 17, 6)
        cursor += 32

    for _ in range(3, n_general):
        raw += bytes(_slice(buffer, cursor, 32))
        cursor += 32

    general = GeneralHeader(
        offset=offset,
        file_number=file_number,
        format_code=format_code,
        sample_bits=bits,
        sample_interval_ms=uint_item(block1, 45, 2) / 16.0,
        record_length_ms=record_length_ms,
        general_header_blocks=general_header_blocks,
        scan_types=scan_types,
        channel_sets_per_scan_type=channel_sets,
        skew_blocks=int(hex_nibbles(block1, 59, 2)),
        extended_header_blocks=int(ec_text),
        external_header_blocks=int(ex_text),
        manufacturer_code=bcd_int(block1, 33, 2),
        manufacturer_serial=bcd_int(block1, 35, 4),
        revision_major=revision_major,
        revision_minor=revision_minor,
        extended_general_header_blocks=extended_general_header_blocks,
        source_point=source_point,
        raw=raw,
        extra=extra,
    )
    return general, cursor


def _parse_channel_sets(buffer: memoryview, offset: int, general: GeneralHeader) -> tuple[list[ChannelSet], int]:
    channel_sets: list[ChannelSet] = []
    cursor = offset
    cs_per_scan = max(general.channel_sets_per_scan_type, 0)
    scan_types = max(general.scan_types, 0)

    for _scan in range(scan_types):
        for _ in range(cs_per_scan):
            if general.revision_major == 3:
                block = _slice(buffer, cursor, 96)
                channel_set = _parse_channel_set_rev3(block, len(channel_sets), general)
                cursor += 96
            else:
                block = _slice(buffer, cursor, 32)
                channel_set = _parse_channel_set_legacy(block, len(channel_sets), general)
                cursor += 32
            channel_sets.append(channel_set)

        if general.skew_blocks > 0:
            cursor += general.skew_blocks * 32

    return channel_sets, cursor


def _parse_channel_set_legacy(block: memoryview, index: int, general: GeneralHeader) -> ChannelSet:
    scan_type = int(hex_nibbles(block, 1, 2))
    cs_text = hex_nibbles(block, 3, 2)
    channel_set_number = -1 if cs_text == "FF" else int(cs_text)
    if channel_set_number <= 0:
        channel_set_number = uint_item(block, 53, 4)

    csse = int(hex_nibbles(block, 23, 1))
    sample_skew = 1 if csse < 1 else 1 << csse
    start = uint_item(block, 5, 4) * 2.0
    end = uint_item(block, 9, 4) * 2.0
    duration = max(end - start, 0.0)
    nominal_samples = int(duration / general.sample_interval_ms) * sample_skew if general.sample_interval_ms else 0

    imp0 = block[6]
    imp1 = block[7]
    sign = -1 if imp1 & 0x80 else 1
    multiplier_power = sign * (((imp1 & 0x7F) << 8) | imp0) / 1024.0

    return ChannelSet(
        index=index,
        scan_type_number=scan_type,
        channel_set_number=channel_set_number,
        channel_type_number=int(hex_nibbles(block, 21, 1)),
        channel_count=int(hex_nibbles(block, 17, 4)),
        sample_skew_per_scan=sample_skew,
        start_time_ms=start,
        end_time_ms=end,
        sample_interval_ms=general.sample_interval_ms / sample_skew if sample_skew else general.sample_interval_ms,
        sample_count=-1 if nominal_samples <= 0 else nominal_samples,
        trace_header_extensions=0,
        trace_length_bytes=0,
        multiplier_power=multiplier_power,
        raw=bytes(block),
    )


def _parse_channel_set_rev3(block: memoryview, index: int, general: GeneralHeader) -> ChannelSet:
    sample_count = uint_item(block, 25, 8)
    trace_extensions = uint_item(block, 55, 2)
    sample_interval_ms = uint_item(block, 47, 6) / 1000.0
    start = sint_item(block, 9, 8) / 1000.0
    end = sint_item(block, 17, 8) / 1000.0
    if start == 0 and end == 0:
        end = sample_interval_ms * sample_count

    return ChannelSet(
        index=index,
        scan_type_number=int(hex_nibbles(block, 1, 2)),
        channel_set_number=uint_item(block, 3, 4),
        channel_type_number=uint_item(block, 7, 2),
        channel_count=uint_item(block, 41, 6),
        sample_skew_per_scan=1,
        start_time_ms=start,
        end_time_ms=end,
        sample_interval_ms=sample_interval_ms,
        sample_count=sample_count,
        trace_header_extensions=trace_extensions,
        trace_length_bytes=sample_byte_count(general.format_code, sample_count) + 20 + 32 * trace_extensions,
        multiplier_power=float_item(block, 33, 8),
        raw=bytes(block),
    )


def _skip_optional_headers(general: GeneralHeader, offset: int) -> int:
    return offset + (general.extended_header_blocks + general.external_header_blocks) * 32


def _parse_demux_traces(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
    warnings: list[str],
) -> list[Trace]:
    traces: list[Trace] = []
    cursor = _find_trace_header(buffer, offset, general, channel_sets)
    while cursor is not None and cursor < len(buffer):
        parsed = _parse_one_trace(buffer, cursor, general, channel_sets)
        if parsed is None:
            next_cursor = _find_trace_header(buffer, cursor + 1, general, channel_sets)
            if next_cursor is None:
                break
            warnings.append(f"Skipped {next_cursor - cursor} bytes before next trace header")
            cursor = next_cursor
            continue

        trace, next_cursor = parsed
        traces.append(trace)
        cursor = _find_trace_header(buffer, next_cursor, general, channel_sets)

    return traces


def _parse_one_trace(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
) -> tuple[Trace, int] | None:
    header = _read_trace_header(buffer, offset, general, channel_sets)
    if header is None:
        return None

    channel_set = _find_channel_set(channel_sets, header.scan_type_number, header.channel_set_number)
    if channel_set is None:
        return None

    trace = Trace(header=header, channel_set=channel_set, format_code=general.format_code, _buffer=buffer)
    return trace, header.sample_offset + header.sample_byte_count


def _read_trace_header(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
) -> TraceHeader | None:
    if offset + 20 > len(buffer):
        return None
    block = buffer[offset : offset + 20]
    ffff = bytes(buffer[general.offset : general.offset + 2])
    if bytes(block[:2]) != ffff:
        return None

    file_text = hex_nibbles(block, 1, 4)
    file_number = uint_item(block, 35, 6) if file_text == "FFFF" else int(file_text)
    if general.file_number >= 0 and file_number != general.file_number:
        return None

    scan_type = int(hex_nibbles(block, 5, 2))
    cs_text = hex_nibbles(block, 7, 2)
    channel_set_number = uint_item(block, 31, 4) if cs_text == "FF" else int(cs_text)
    channel_set = _find_channel_set(channel_sets, scan_type, channel_set_number)
    if channel_set is None or channel_set.channel_count < 1:
        return None

    trace_text = hex_nibbles(block, 9, 4)
    trace_number = -1 if trace_text == "FFFF" else int(trace_text)
    extended_count = uint_item(block, 19, 2)
    extended_offset = offset + 20
    extended_size = extended_count * 32
    if extended_offset + extended_size > len(buffer):
        return None
    extended = buffer[extended_offset : extended_offset + extended_size]

    extended_samples = 0
    if extended_count:
        if general.revision_major == 3:
            extended_samples = uint_item(extended, 49, 8)
            if trace_number < 0:
                trace_number = uint_item(extended, 43, 6)
        else:
            extended_samples = uint_item(extended, 15, 6)

    sample_count, byte_count = _resolve_trace_sample_count(
        buffer,
        offset,
        20 + extended_size,
        general,
        channel_set,
        extended_samples,
        channel_sets,
    )
    if sample_count <= 0:
        return None

    return TraceHeader(
        offset=offset,
        file_number=file_number,
        scan_type_number=scan_type,
        channel_set_number=channel_set_number,
        trace_number=trace_number,
        extended_header_count=extended_count,
        sample_count=sample_count,
        sample_offset=offset + 20 + extended_size,
        sample_byte_count=byte_count,
        raw=bytes(block),
        extended_raw=bytes(extended),
    )


def _resolve_trace_sample_count(
    buffer: memoryview,
    offset: int,
    header_len: int,
    general: GeneralHeader,
    channel_set: ChannelSet,
    extended_samples: int,
    channel_sets: list[ChannelSet],
) -> tuple[int, int]:
    candidates: list[int] = []
    if channel_set.trace_length_bytes > header_len:
        candidates.append(channel_set.trace_length_bytes)
    if extended_samples > 0:
        candidates.append(header_len + sample_byte_count(general.format_code, extended_samples))
    if channel_set.sample_count > 0:
        candidates.append(header_len + sample_byte_count(general.format_code, channel_set.sample_count))

    if channel_set.end_time_ms > channel_set.start_time_ms and general.sample_interval_ms:
        nominal = int((channel_set.end_time_ms - channel_set.start_time_ms) / general.sample_interval_ms)
        for sample_count in (
            nominal * channel_set.sample_skew_per_scan + 1,
            nominal * channel_set.sample_skew_per_scan,
            nominal + 1,
            nominal,
        ):
            if sample_count > 0:
                candidates.append(header_len + sample_byte_count(general.format_code, sample_count))

    for length in dict.fromkeys(candidates):
        if length <= header_len or offset + length > len(buffer):
            continue
        next_header = _check_trace_header(buffer, offset + length, general, channel_sets)
        if next_header or offset + length == len(buffer):
            return _samples_from_length(general.format_code, length - header_len)

    min_len = candidates[-1] if candidates else header_len
    next_offset = _find_trace_header(buffer, offset + min_len, general, channel_sets)
    if next_offset is None:
        next_offset = len(buffer)
    return _samples_from_length(general.format_code, max(0, next_offset - offset - header_len))


def _samples_from_length(format_code: int, samples_bytes: int) -> tuple[int, int]:
    bits = sample_bits(format_code)
    if bits <= 0:
        return 0, 0
    sample_count = int((samples_bytes * 8) / bits)
    return sample_count, sample_byte_count(format_code, sample_count)


def _find_trace_header(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
) -> int | None:
    for pos in range(max(offset, 0), len(buffer) - 19):
        if _check_trace_header(buffer, pos, general, channel_sets):
            return pos
    return None


def _check_trace_header(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
) -> bool:
    return _read_trace_header_shallow(buffer, offset, general, channel_sets) is not None


def _read_trace_header_shallow(
    buffer: memoryview,
    offset: int,
    general: GeneralHeader,
    channel_sets: list[ChannelSet],
) -> tuple[int, int] | None:
    if offset == len(buffer):
        return None
    if offset + 20 >= len(buffer):
        return None
    block = buffer[offset : offset + 20]
    ffff = bytes(buffer[general.offset : general.offset + 2])
    if bytes(block[:2]) != ffff:
        return None
    file_text = hex_nibbles(block, 1, 4)
    file_number = uint_item(block, 35, 6) if file_text == "FFFF" else int(file_text)
    if general.file_number >= 0 and file_number != general.file_number:
        return None
    scan_type = int(hex_nibbles(block, 5, 2))
    cs_text = hex_nibbles(block, 7, 2)
    channel_set_number = uint_item(block, 31, 4) if cs_text == "FF" else int(cs_text)
    if _find_channel_set(channel_sets, scan_type, channel_set_number) is None:
        return None
    extended_count = uint_item(block, 19, 2)
    if offset + 20 + 32 * extended_count > len(buffer):
        return None
    return scan_type, channel_set_number


def _find_channel_set(
    channel_sets: list[ChannelSet],
    scan_type_number: int,
    channel_set_number: int,
) -> ChannelSet | None:
    for channel_set in channel_sets:
        if (
            channel_set.scan_type_number == scan_type_number
            and channel_set.channel_set_number == channel_set_number
        ):
            return channel_set
    return None


def _slice(buffer: memoryview, offset: int, length: int) -> memoryview:
    if offset < 0 or offset + length > len(buffer):
        raise SegDFormatError("Unexpected end of SEG-D buffer")
    return buffer[offset : offset + length]
