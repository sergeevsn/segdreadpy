#!/usr/bin/env python3
"""Example: read bundled SEG-D, print metadata, save a wiggle plot.

Requires segdreadpy and matplotlib::

    pip install -e ".[plot]"
    python examples/readsegd.py
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import fields
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from segdreadpy import SegDFile
from segdreadpy.headers import ChannelSet, GeneralHeader

EXAMPLES_DIR = Path(__file__).resolve().parent
DEFAULT_SEGD = EXAMPLES_DIR / "data" / "100.segd"
DEFAULT_PLOT = EXAMPLES_DIR / "output" / "wiggle_100.png"

CHANNEL_SET_COLORS = [
    "#1f77b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#9467bd",
    "#8c564b",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
]


def print_general_metadata(general: GeneralHeader) -> None:
    print("=== General header ===")
    skip = {"raw", "extra"}
    for field in fields(general):
        if field.name in skip:
            continue
        print(f"  {field.name}: {getattr(general, field.name)}")
    if general.extra:
        print("  extra:")
        for key, value in general.extra.items():
            print(f"    {key}: {value}")
    print(f"  is_demultiplexed: {general.is_demultiplexed}")
    print(f"  bytes_per_sample: {general.bytes_per_sample}")


def color_for_channel_set(channel_set_number: int) -> str:
    index = max(0, channel_set_number - 1)
    return CHANNEL_SET_COLORS[index % len(CHANNEL_SET_COLORS)]


def normalize_trace(samples: np.ndarray) -> np.ndarray:
    data = samples.astype(np.float64, copy=False)
    peak = float(np.max(np.abs(data)))
    return data / peak if peak > 0 else data


def plot_wiggles(
    traces: list[tuple[int, int, np.ndarray]],
    *,
    sample_interval_ms: float,
    output_path: Path,
    trace_spacing: float = 1.0,
    fill_positive: bool = True,
) -> None:
    if not traces:
        raise ValueError("No traces to plot")

    n_traces = len(traces)
    n_samples = max(samples.size for _, _, samples in traces)
    time_ms = np.arange(n_samples, dtype=np.float64) * sample_interval_ms
    wiggle_half_width = 0.45 * trace_spacing

    fig, ax = plt.subplots(figsize=(max(10, n_traces * 0.35), 8), layout="tight")
    tick_positions: list[float] = []
    tick_labels: list[str] = []

    for index, (channel_set_number, trace_number, samples) in enumerate(traces):
        offset = index * trace_spacing
        tick_positions.append(offset)
        tick_labels.append(f"CS{channel_set_number} T{trace_number}")
        scaled = normalize_trace(samples) * wiggle_half_width
        x = scaled + offset
        color = color_for_channel_set(channel_set_number)
        ax.plot(x, time_ms, color=color, linewidth=0.6)
        if fill_positive:
            ax.fill_betweenx(time_ms, offset, x, where=(scaled > 0), color=color, alpha=0.35)
        ax.axvline(offset, color="#cccccc", linewidth=0.25, zorder=0)

    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=90, ha="center", fontsize=7)
    for label, (channel_set_number, _, _) in zip(ax.get_xticklabels(), traces):
        label.set_color(color_for_channel_set(channel_set_number))

    ax.set_ylabel("Time (ms)")
    ax.set_title("SEG-D wiggle plot (per-trace normalized, color = channel set)")
    ax.set_xlim(-trace_spacing, (n_traces - 1) * trace_spacing + trace_spacing)
    ax.set_ylim(time_ms[-1], 0.0)
    ax.grid(True, axis="y", alpha=0.25)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def load_traces(path: Path) -> tuple[GeneralHeader, list[ChannelSet], list[tuple[int, int, np.ndarray]]]:
    with SegDFile.open(path, mmap_file=False) as segd:
        general = segd.general
        channel_sets = list(segd.channel_sets)
        trace_rows = [
            (
                trace.channel_set_number,
                trace.trace_number,
                np.asarray(trace.samples(), dtype=np.float64),
            )
            for trace in segd.iter_traces()
        ]
    return general, channel_sets, trace_rows


def resolve_path(path: Path, base: Path) -> Path:
    return path if path.is_absolute() else base / path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "segd_file",
        nargs="?",
        type=Path,
        default=DEFAULT_SEGD,
        help="Path to SEG-D file (default: examples/data/100.segd)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_PLOT,
        help="Output PNG (default: examples/output/wiggle_100.png)",
    )
    args = parser.parse_args(argv)

    segd_path = resolve_path(args.segd_file, EXAMPLES_DIR)
    if not segd_path.exists():
        print(f"File not found: {segd_path}", file=sys.stderr)
        return 1

    print(f"Reading: {segd_path}")
    general, channel_sets, trace_rows = load_traces(segd_path)

    print_general_metadata(general)
    print()
    print(f"=== Channel sets ({len(channel_sets)}) ===")
    for cs in channel_sets:
        print(
            f"  scan={cs.scan_type_number} CS={cs.channel_set_number}: "
            f"channels={cs.channel_count}, samples={cs.sample_count}, "
            f"interval={cs.sample_interval_ms} ms, "
            f"time={cs.start_time_ms}..{cs.end_time_ms} ms"
        )
    print()
    print(f"=== Traces ({len(trace_rows)}) ===")
    for channel_set_number, trace_number, samples in trace_rows:
        print(f"  CS={channel_set_number} trace={trace_number} samples={samples.size}")

    output_path = resolve_path(args.output, EXAMPLES_DIR)
    plot_wiggles(
        trace_rows,
        sample_interval_ms=general.sample_interval_ms,
        output_path=output_path,
    )
    print()
    print(f"Wiggle plot saved: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
