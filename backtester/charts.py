"""Static charts for the README, drawn in a light and a dark version.

Colors follow the series, never its rank: my mix is always slot 1, the Nifty 50
slot 2, the index blend slot 3 and the S&P 500 slot 4. The four slots pass the
colorblind separation checks in both themes. Some light theme slots sit below
3:1 contrast on white, so every line also carries a direct end label and the
README has the same numbers in tables.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from . import metrics as m  # noqa: E402
from .analysis import MAIN, Analysis  # noqa: E402

THEMES = {
    "light": {
        "surface": "#ffffff",
        "ink": "#191919",
        "ink2": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "series": ["#257de0", "#f47230", "#00b894", "#f2a600"],
    },
    "dark": {
        "surface": "#191919",
        "ink": "#efefef",
        "ink2": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "series": ["#338ced", "#e76624", "#00a888", "#d28e05"],
    },
}

MINUS = "−"


def _rupees(v: float, _pos=None) -> str:
    if abs(v) >= 1e7:
        return f"₹{v / 1e7:g}Cr"
    if abs(v) >= 1e5:
        return f"₹{v / 1e5:g}L"
    if v == 0:
        return "₹0"
    return f"₹{v / 1e3:g}K"


def _rupees_label(v: float) -> str:
    if abs(v) >= 1e7:
        return f"₹{v / 1e7:.2f} Cr"
    return f"₹{v / 1e5:.2f}L"


def _pct(v: float, _pos=None) -> str:
    s = f"{abs(v) * 100:.0f}%"
    return f"{MINUS}{s}" if v < 0 else s


def _pct_label(v: float) -> str:
    s = f"{abs(v) * 100:.1f}%"
    return f"{MINUS}{s}" if v < 0 else f"+{s}"


def _font_family() -> list[str]:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    wanted = ["Inter", "Helvetica Neue", "Segoe UI", "DejaVu Sans"]
    return [f for f in wanted if f in installed] or ["DejaVu Sans"]


def _style(theme: dict):
    plt.rcParams.update({
        "font.family": _font_family(),
        "font.size": 10,
        "axes.facecolor": theme["surface"],
        "figure.facecolor": theme["surface"],
        "savefig.facecolor": theme["surface"],
        "text.color": theme["ink"],
        "axes.labelcolor": theme["ink2"],
        "xtick.color": theme["ink2"],
        "ytick.color": theme["ink2"],
        "axes.edgecolor": theme["axis"],
    })


def _frame(theme: dict, title: str, subtitle: str):
    fig = plt.figure(figsize=(9, 4.8), dpi=200)
    ax = fig.add_axes([0.075, 0.12, 0.74, 0.66])
    fig.text(0.075, 0.93, title, fontsize=13, fontweight="bold", color=theme["ink"])
    fig.text(0.075, 0.885, subtitle, fontsize=9.5, color=theme["ink2"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(theme["axis"])
    ax.spines["bottom"].set_linewidth(1)
    ax.grid(axis="y", color=theme["grid"], linewidth=1, linestyle="-")
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", length=0, labelsize=9, pad=6)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    return fig, ax


def _color(a: Analysis, name: str, theme: dict) -> str:
    """Fixed colour per entity: the mix, the Nifty 50, the blend, the S&P 500."""
    order = [MAIN, a.nifty_name, a.blend_name, a.portfolio.benchmarks[1].name if len(a.portfolio.benchmarks) > 1 else None]
    return theme["series"][order.index(name)] if name in order else theme["ink2"]


def _x(index: pd.PeriodIndex) -> pd.DatetimeIndex:
    return index.to_timestamp(how="end").normalize()


def _line(ax, x, y, color, theme, label):
    ax.plot(x, y, color=color, linewidth=2, solid_capstyle="round", solid_joinstyle="round", label=label)
    ax.plot(
        x[-1:], y[-1:], marker="o", markersize=8, color=color,
        markeredgecolor=theme["surface"], markeredgewidth=2, linestyle="none",
    )


def _end_labels(fig, ax, items, theme, min_gap_px=None):
    """items: list of (y_value, text). Labels sit in the right margin; when two
    would collide they spread apart and a thin leader line ties each to its line."""
    if not items:
        return
    fig.canvas.draw()
    if min_gap_px is None:
        min_gap_px = 9 * fig.dpi / 72 * 1.4
    x_end = ax.get_xlim()[1]
    to_px = ax.transData.transform
    from_px = ax.transData.inverted().transform
    pts = sorted(
        ((to_px((x_end, y))[1], y, text) for y, text in items), key=lambda t: t[0]
    )
    placed = []
    for py, y, text in pts:
        if placed and py - placed[-1][0] < min_gap_px:
            py = placed[-1][0] + min_gap_px
        placed.append((py, y, text))
    # Shift the stack down if it ran past the top of the plot.
    top = ax.transAxes.transform((0, 1))[1]
    overflow = placed[-1][0] - top
    if overflow > 0:
        placed = [(py - overflow, y, t) for py, y, t in placed]
    x_px_end = to_px((x_end, 0))[0]
    label_x_px = x_px_end + 22
    for py, y, text in placed:
        y_line_px = to_px((x_end, y))[1]
        lx, ly = from_px((label_x_px, py))
        if abs(py - y_line_px) > 2:
            sx, sy = from_px((x_px_end + 7, y_line_px))
            ex, ey = from_px((label_x_px - 4, py))
            ax.plot([sx, ex], [sy, ey], color=theme["ink2"], linewidth=0.75, clip_on=False)
        else:
            lx, ly = from_px((x_px_end + 10, y_line_px))
        ax.text(lx, ly, text, va="center", ha="left", fontsize=9, color=theme["ink"], clip_on=False)


def _xlim(ax):
    """Exactly the data's first and last month, so no empty year sits at either end."""
    xs = []
    for line in ax.get_lines():
        data = list(line.get_xdata())
        if len(data) > 1:
            xs.extend(mdates.date2num(data))
    return (min(xs), max(xs)) if xs else ax.get_xlim()


def _legend(ax, theme):
    leg = ax.legend(
        loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False,
        fontsize=9, handlelength=1.6, handletextpad=0.5, columnspacing=1.4, borderaxespad=0.3,
    )
    for text in leg.get_texts():
        text.set_color(theme["ink2"])


def growth_chart(a: Analysis, theme_name: str, path: Path):
    theme = THEMES[theme_name]
    _style(theme)
    order = [MAIN, a.nifty_name, a.blend_name, a.portfolio.benchmarks[1].name]
    start = a.start.strftime("%b %Y")
    fig, ax = _frame(
        theme,
        f"{_rupees_label(a.initial)} put into this mix in {start}",
        "Same weights throughout"
        + ("" if a.rebalance == "none" else f", reset {a.rebalance}")
        + ", US holdings counted in rupees, against plain index funds",
    )
    labels = []
    for name, color in zip(order, theme["series"]):
        if not name or name not in a.lump:
            continue
        res = a.lump[name]
        x = _x(res.values.index)
        _line(ax, x, res.values.values, color, theme, name)
        labels.append((res.final_value, _rupees_label(res.final_value)))
    ax.yaxis.set_major_formatter(FuncFormatter(_rupees))
    lo, hi = _xlim(ax)
    ax.set_xlim(lo, hi)
    if hi - lo > 12 * 365:
        ax.xaxis.set_major_locator(mdates.YearLocator(base=2))
    _legend(ax, theme)
    _end_labels(fig, ax, labels, theme)
    fig.savefig(path)
    plt.close(fig)


def sip_chart(a: Analysis, theme_name: str, path: Path):
    theme = THEMES[theme_name]
    _style(theme)
    monthly = f"₹{a.monthly:,.0f}"
    fig, ax = _frame(
        theme,
        f"{monthly} every month since {a.start.strftime('%b %Y')}",
        "Monthly SIP split by today's weights, against the same SIP into a Nifty 50 index fund",
    )
    me, nifty = a.sip[MAIN], a.sip[a.nifty_name]
    x = _x(me.values.index)
    ax.plot(x, me.invested.values, color=theme["ink2"], linewidth=1.5, label="Money put in")
    _line(ax, x, me.values.values, theme["series"][0], theme, MAIN)
    _line(ax, x, nifty.values.values, theme["series"][1], theme, a.nifty_name)
    ax.yaxis.set_major_formatter(FuncFormatter(_rupees))
    lo, hi = _xlim(ax)
    ax.set_xlim(lo, hi)
    if hi - lo > 12 * 365:
        ax.xaxis.set_major_locator(mdates.YearLocator(base=2))
    _legend(ax, theme)
    _end_labels(
        fig, ax,
        [
            (me.final_value, _rupees_label(me.final_value)),
            (nifty.final_value, _rupees_label(nifty.final_value)),
            (me.total_invested, _rupees_label(me.total_invested)),
        ],
        theme,
    )
    fig.savefig(path)
    plt.close(fig)


def drawdown_chart(a: Analysis, theme_name: str, path: Path):
    theme = THEMES[theme_name]
    _style(theme)
    fig, ax = _frame(
        theme,
        "How far below its last peak, month by month",
        "Drawdown of the mix and of the Nifty 50, in rupees",
    )
    labels = []
    for name, color in ((MAIN, theme["series"][0]), (a.nifty_name, theme["series"][1])):
        dd = m.drawdown_series(m.twr_returns(a.lump[name]))
        x = _x(dd.index)
        if name == MAIN:
            ax.fill_between(x, dd.values, 0, color=color, alpha=0.10, linewidth=0)
        ax.plot(x, dd.values, color=color, linewidth=2, solid_capstyle="round", label=name)
        low = dd.idxmin()
        ax.plot(
            _x(pd.PeriodIndex([low])), [dd.min()], marker="o", markersize=8, color=color,
            markeredgecolor=theme["surface"], markeredgewidth=2, linestyle="none",
        )
        ax.annotate(
            f"{_pct_label(dd.min())}  {low.strftime('%b %Y')}",
            xy=(_x(pd.PeriodIndex([low]))[0], dd.min()), xytext=(8, -4),
            textcoords="offset points", fontsize=9, color=theme["ink"], va="top",
        )
        labels.append(dd.min())
    ax.axhline(0, color=theme["axis"], linewidth=1)
    ax.set_ylim(min(labels) * 1.25, 0.02)
    ax.yaxis.set_major_formatter(FuncFormatter(_pct))
    lo, hi = _xlim(ax)
    ax.set_xlim(lo, hi)
    if hi - lo > 12 * 365:
        ax.xaxis.set_major_locator(mdates.YearLocator(base=2))
    _legend(ax, theme)
    fig.savefig(path)
    plt.close(fig)


def rolling_chart(a: Analysis, theme_name: str, path: Path):
    theme = THEMES[theme_name]
    _style(theme)
    roll = a.rolling
    if roll.empty:
        return
    years = a.rolling_months / 12
    beat = (roll[MAIN] > roll[a.nifty_name]).mean()
    fig, ax = _frame(
        theme,
        f"Yearly return over every {years:g} year stretch",
        f"Each point is the return of the {years:g} years ending that month. "
        f"The mix beat the Nifty 50 in {beat:.0%} of them",
    )
    labels = []
    for name in roll.columns:
        color = _color(a, name, theme)
        x = _x(roll.index)
        _line(ax, x, roll[name].values, color, theme, name)
        labels.append((roll[name].iloc[-1], _pct_label(roll[name].iloc[-1])))
    ax.axhline(0, color=theme["axis"], linewidth=1)
    ax.yaxis.set_major_formatter(FuncFormatter(_pct))
    lo, hi = _xlim(ax)
    ax.set_xlim(lo, hi)
    if hi - lo > 12 * 365:
        ax.xaxis.set_major_locator(mdates.YearLocator(base=2))
    _legend(ax, theme)
    _end_labels(fig, ax, labels, theme)
    fig.savefig(path)
    plt.close(fig)


def draw_all(a: Analysis, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for theme in THEMES:
        for name, fn in (
            ("growth", growth_chart),
            ("sip", sip_chart),
            ("drawdown", drawdown_chart),
            ("rolling", rolling_chart),
        ):
            path = out_dir / f"{name}_{theme}.png"
            fn(a, theme, path)
            made.append(path)
    return made
