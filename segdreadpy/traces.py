from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .decoders import decode_samples
from .headers import ChannelSet, TraceHeader


@dataclass
class Trace:
    header: TraceHeader
    channel_set: ChannelSet
    format_code: int
    _buffer: memoryview
    _samples_cache: np.ndarray | None = None

    @property
    def scan_type_number(self) -> int:
        return self.header.scan_type_number

    @property
    def channel_set_number(self) -> int:
        return self.header.channel_set_number

    @property
    def trace_number(self) -> int:
        return self.header.trace_number

    @property
    def sample_count(self) -> int:
        return self.header.sample_count

    @property
    def sample_interval_ms(self) -> float:
        return self.channel_set.sample_interval_ms

    def samples(self, cache: bool = True) -> np.ndarray:
        if cache and self._samples_cache is not None:
            return self._samples_cache

        start = self.header.sample_offset
        stop = start + self.header.sample_byte_count
        decoded = decode_samples(
            self.format_code,
            self._buffer[start:stop],
            self.header.sample_count,
            self.channel_set.multiplier_power,
        )
        if cache:
            self._samples_cache = decoded
        return decoded
