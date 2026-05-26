from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GeneralHeader:
    offset: int
    file_number: int
    format_code: int
    sample_bits: int
    sample_interval_ms: float
    record_length_ms: float
    general_header_blocks: int
    scan_types: int
    channel_sets_per_scan_type: int
    skew_blocks: int
    extended_header_blocks: int
    external_header_blocks: int
    manufacturer_code: int
    manufacturer_serial: int
    revision_major: int = 0
    revision_minor: int = 0
    extended_general_header_blocks: int = 0
    source_point: int = 0
    raw: bytes = b""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_demultiplexed(self) -> bool:
        return self.format_code // 100 > 0

    @property
    def bytes_per_sample(self) -> float:
        return self.sample_bits / 8.0


@dataclass(frozen=True)
class ChannelSet:
    index: int
    scan_type_number: int
    channel_set_number: int
    channel_type_number: int
    channel_count: int
    sample_skew_per_scan: int
    start_time_ms: float
    end_time_ms: float
    sample_interval_ms: float
    sample_count: int
    trace_header_extensions: int
    trace_length_bytes: int
    multiplier_power: float
    raw: bytes = b""


@dataclass(frozen=True)
class TraceHeader:
    offset: int
    file_number: int
    scan_type_number: int
    channel_set_number: int
    trace_number: int
    extended_header_count: int
    sample_count: int
    sample_offset: int
    sample_byte_count: int
    raw: bytes = b""
    extended_raw: bytes = b""
