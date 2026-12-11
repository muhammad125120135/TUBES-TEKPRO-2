"""Styling dan pembuatan seluruh grafik Matplotlib aplikasi.

Modul ini tidak mengetahui Streamlit sama sekali: fungsi di sini
menerima hasil analisis dan mengembalikan objek ``Figure`` siap render.
"""

from __future__ import annotations

from typing import Sequence

import matplotlib

matplotlib.use("Agg")

from matplotlib import dates as mdates  # noqa: E402
from matplotlib import pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from modules.analyzer import BusyHourReport, HealthTrend  # noqa: E402

PRIMARY_COLOR = "#2F6B4F"
ACCENT_COLOR = "#D99145"
TEXT_COLOR = "#1C2B22"
MUTED_TEXT_COLOR = "#5B6B60"
GRID_COLOR = "#C9D8C7"
SPINE_COLOR = "#B8CEB4"

HOUR_TICK_STEP = 2
DATE_FORMAT = "%d/%m"


def _style_figure(figure: Figure) -> Figure:
    """Selaraskan figure dengan tema terang aplikasi."""
    figure.patch.set_alpha(0)
    for axes in figure.axes:
        axes.set_facecolor("none")
        axes.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
        axes.set_axisbelow(True)
        for side in ("top", "right"):
            axes.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            axes.spines[side].set_color(SPINE_COLOR)
        axes.tick_params(colors=TEXT_COLOR, labelsize=9)
        axes.xaxis.label.set_color(TEXT_COLOR)
        axes.yaxis.label.set_color(TEXT_COLOR)
        axes.title.set_color(TEXT_COLOR)
    return figure


def plot_busy_hours(report: BusyHourReport) -> Figure:
    """Buat diagram batang jumlah kegiatan untuk tiap jam."""
    hour_total = len(report.hour_counts)
    tick_hours = list(range(0, hour_total, HOUR_TICK_STEP))

    figure, axes = plt.subplots(figsize=(10, 2.6))
    axes.bar(range(hour_total), report.hour_counts, color=PRIMARY_COLOR, width=0.8)
    axes.set_xticks(tick_hours)
    axes.set_xticklabels([f"{hour:02d}:00" for hour in tick_hours])
    axes.set_xlabel("Jam")
    axes.set_ylabel("Jumlah kegiatan")
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.set_ylim(0, max(report.peak_count, 1) + 1)

    _style_figure(figure)
    figure.tight_layout()
    return figure


def plot_health_trends(trends: Sequence[HealthTrend]) -> Figure:
    """Buat panel tren harian untuk setiap metrik target."""
    figure, _ = plt.subplots(
        1,
        max(len(trends), 1),
        figsize=(11, 2.9),
        sharex=True,
    )
    for axes, trend in zip(figure.axes, trends):
        axes.set_title(
            f"{trend.metric.label} — target {trend.target:g} {trend.metric.unit}",
            fontsize=10,
        )
        axes.set_ylabel(trend.metric.unit)
        axes.xaxis.set_major_formatter(mdates.DateFormatter(DATE_FORMAT))
        axes.tick_params(axis="x", labelsize=8)
        if not trend.has_series:
            axes.text(
                0.5,
                0.5,
                "Butuh minimal 2 catatan",
                ha="center",
                va="center",
                transform=axes.transAxes,
                fontsize=9,
                color=MUTED_TEXT_COLOR,
            )
            continue
        axes.plot(
            trend.dates,
            trend.values,
            color=PRIMARY_COLOR,
            marker="o",
            markersize=4,
            linewidth=1.8,
        )
        axes.axhline(
            trend.target,
            color=ACCENT_COLOR,
            linestyle="--",
            linewidth=1.2,
        )

    _style_figure(figure)
    figure.tight_layout()
    return figure