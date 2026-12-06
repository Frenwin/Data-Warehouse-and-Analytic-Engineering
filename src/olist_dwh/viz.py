"""Gaya chart matplotlib untuk notebook (palet tervalidasi CVD, garis tipis, grid samar)."""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

# urutan kategori tetap (lulus validasi CVD untuk slot berdampingan)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
MUTED = "#b6d5f8"   # langkah terang dari hue biru, untuk konteks/de-emphasis


def setup() -> None:
    mpl.rcParams.update({
        "figure.dpi": 110,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "grid.linestyle": "-",
        "axes.axisbelow": True,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlecolor": INK,
        "axes.labelcolor": INK_2,
        "axes.labelsize": 9.5,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "ytick.left": False,
        "legend.frameon": False,
        "legend.fontsize": 9,
        "legend.labelcolor": INK_2,
        "lines.linewidth": 2,
        "lines.solid_capstyle": "round",
        "lines.solid_joinstyle": "round",
        "font.size": 9.5,
        "axes.prop_cycle": mpl.cycler(color=SERIES),
    })


def compact(x, _pos=None) -> str:
    """0 / 10K / 2.5M — label sumbu ringkas."""
    a = abs(x)
    if a >= 1e9:
        return f"{x / 1e9:.1f}B".replace(".0B", "B")
    if a >= 1e6:
        return f"{x / 1e6:.1f}M".replace(".0M", "M")
    if a >= 1e4:
        return f"{x / 1e3:.0f}K"
    return f"{x:,.0f}"


COMPACT = FuncFormatter(compact)
PCT = FuncFormatter(lambda x, _p: f"{x:.0f}%")


def title(ax, text: str, sub: str | None = None) -> None:
    """Judul kiri + subjudul abu-abu di bawahnya (tidak bertumpuk)."""
    ax.set_title(text, pad=22 if sub else 8)
    if sub:
        ax.text(0, 1.015, sub, transform=ax.transAxes, color=INK_2, fontsize=9, va="bottom")


def hbar(ax, labels, values, color=SERIES[0], fmt="{:,.0f}", height=0.6):
    """Bar horizontal tipis dengan nilai di ujung bar (label selektif cukup lewat fmt)."""
    y = range(len(labels))
    ax.barh(list(y), values, color=color, height=height)
    ax.set_yticks(list(y), labels)
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    xmax = max(values) if len(values) else 1
    for yi, v in zip(y, values):
        ax.text(v + xmax * 0.01, yi, fmt.format(v), va="center", color=INK, fontsize=8.5)
    ax.set_xlim(0, xmax * 1.15)
    return ax


plt_close = plt.close
