"""Markdown, CSV and JSON output."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from .analysis import MAIN, Analysis

MINUS = "−"


def pct(v: float, signed: bool = False, digits: int = 1) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    s = f"{abs(v) * 100:.{digits}f}%"
    if round(abs(v) * 100, digits) == 0:
        return s
    if v < 0:
        return MINUS + s
    return ("+" + s) if signed else s


def pts(v: float, digits: int = 1) -> str:
    """A difference between two percentages, in percentage points."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    s = f"{abs(v) * 100:.{digits}f} pts"
    if round(abs(v) * 100, digits) == 0:
        return s
    return (MINUS if v < 0 else "+") + s


def num(v: float, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    s = f"{abs(v):.{digits}f}"
    return MINUS + s if v < 0 else s


def rupees(v: float) -> str:
    """Indian digit grouping, for example 12,34,567."""
    n = int(round(abs(v)))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("₹" if v >= 0 else MINUS + "₹") + s


def table(headers: list[str], rows: list[list[str]], align: str) -> str:
    """align is one letter per column: l or r."""
    sep = ["-:" if a == "r" else ":-" for a in align]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(sep) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def verdict(a: Analysis) -> list[str]:
    lump, sip = a.summary_lump, a.summary_sip
    nifty = a.nifty_name
    me_c, n_c = lump.loc[MAIN, "cagr"], lump.loc[nifty, "cagr"]
    me_x, n_x = sip.loc[MAIN, "xirr"], sip.loc[nifty, "xirr"]
    word = "beat" if me_c > n_c else "trailed"
    sip_word = "beat" if me_x > n_x else "trailed"
    lines = [
        f"* **Lump sum:** the mix grew {pct(me_c)} a year against {pct(n_c)} for the {nifty}, "
        f"so it {word} the index by {abs(me_c - n_c) * 100:.1f} percentage points a year.",
        f"* **Monthly SIP:** XIRR {pct(me_x)} against {pct(n_x)} for the same SIP into the {nifty}, "
        f"so it {sip_word} the index by {abs(me_x - n_x) * 100:.1f} percentage points a year.",
    ]
    if a.portfolio.blend:
        b = a.portfolio.blend.get("name", "Index blend")
        lines.append(
            f"* **Against an index fund version of the same India and US split ({b}):** "
            f"{pct(me_c)} versus {pct(lump.loc[b, 'cagr'])} a year."
        )
    lines.append(
        f"* **Risk:** worst fall from a peak was {pct(lump.loc[MAIN, 'max_drawdown'])} for the mix "
        f"and {pct(lump.loc[nifty, 'max_drawdown'])} for the {nifty}. "
        f"Yearly volatility {pct(lump.loc[MAIN, 'volatility'])} versus {pct(lump.loc[nifty, 'volatility'])}."
    )
    return lines


def markdown(a: Analysis) -> str:
    p = a.portfolio
    nifty = a.nifty_name
    rebal = "never rebalanced" if a.rebalance == "none" else f"rebalanced {a.rebalance}"
    out = [
        f"## Results: {a.start.strftime('%b %Y')} to {a.end.strftime('%b %Y')}",
        "",
        f"{p.name}: lump sum {rupees(a.initial)} in the first month, or a SIP of "
        f"{rupees(a.monthly)} every month, {rebal}. All values in rupees. "
        + ("Index history fills in before a fund existed." if a.use_proxies else "Only each fund's own history is used."),
        "",
        *verdict(a),
        "",
        "### Lump sum",
        "",
    ]
    rows = []
    for name, r in a.summary_lump.iterrows():
        rows.append([
            name, rupees(r["final_value"]), pct(r["cagr"]), pct(r["volatility"]),
            pct(r["max_drawdown"]), num(r["return_per_risk"]), num(r["sharpe"]), num(r.get("beta", float("nan"))),
        ])
    out.append(table(
        ["Strategy", "Final value", "CAGR", "Volatility", "Max drawdown", "Return per risk", "Sharpe", f"Beta vs {nifty}"],
        rows, "lrrrrrrr",
    ))
    out += ["", "### Monthly SIP", ""]
    rows = []
    for name, r in a.summary_sip.iterrows():
        rows.append([
            name, rupees(r["invested"]), rupees(r["final_value"]),
            pct(r["final_value"] / r["invested"] - 1, signed=True), pct(r["xirr"]),
        ])
    out.append(table(["Strategy", "Put in", "Final value", "Gain", "XIRR"], rows, "lrrrr"))

    if not a.trailing.empty:
        out += ["", "### Trailing returns, a fresh lump sum at the start of each window", ""]
        cols = list(a.trailing.columns)
        rows = [[name] + [pct(a.trailing.loc[name, c]) for c in cols] for name in a.trailing.index]
        out.append(table(["Strategy"] + [f"{c} CAGR" for c in cols], rows, "l" + "r" * len(cols)))

    if not a.rolling_stats.empty:
        yrs = a.rolling_months // 12
        label = f"{yrs} year" if a.rolling_months % 12 == 0 else f"{a.rolling_months} month"
        out += ["", f"### Rolling {label} returns (yearly rate), every start month in the window", ""]
        rows = []
        for name, r in a.rolling_stats.iterrows():
            rows.append([name, str(int(r["windows"])), pct(r["worst"]), pct(r["median"]), pct(r["best"]),
                         pct(r["share_positive"], digits=0), pct(r["share_beat_nifty"], digits=0)])
        out.append(table(["Strategy", "Windows", "Worst", "Median", "Best", "Positive", f"Beat {nifty}"],
                         rows, "lrrrrrr"))

    out += ["", "### Each holding on its own", ""]
    rows = []
    for _, h in a.holdings.iterrows():
        rows.append([
            h["name"], pct(h["weight"]), h["from"].strftime("%b %Y"), pct(h["cagr"]),
            pct(h["nifty_cagr_same_months"]), pts(h["cagr"] - h["nifty_cagr_same_months"]),
            pct(h["max_drawdown"]), pct(h["contribution"], signed=True),
        ])
    out.append(table(
        ["Holding", "Weight", "Data from", "CAGR", f"{nifty} same months", "Difference",
         "Max drawdown", "Share of gain"],
        rows, "lrlrrrrr",
    ))
    out += [
        "",
        f"Share of gain is the rupee gain each holding added to the buy and hold lump sum, "
        f"as a share of the {rupees(a.initial)} put in. The column adds up to the total gain.",
    ]
    if a.notes:
        out += ["", "### Where the history comes from", ""] + [f"* {n}" for n in a.notes]
    return "\n".join(out) + "\n"


def timeseries(a: Analysis) -> pd.DataFrame:
    cols = {}
    for name, r in a.lump.items():
        cols[f"lump: {name}"] = r.values
    for name, r in a.sip.items():
        cols[f"sip: {name}"] = r.values
    any_sip = next(iter(a.sip.values()))
    cols["sip: money put in"] = any_sip.invested
    df = pd.DataFrame(cols)
    df.index = df.index.astype(str)
    df.index.name = "month"
    return df


def write_all(a: Analysis, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "markdown": out_dir / "summary.md",
        "json": out_dir / "summary.json",
        "csv": out_dir / "timeseries.csv",
    }
    paths["markdown"].write_text(markdown(a))
    timeseries(a).round(2).to_csv(paths["csv"])

    def clean(df: pd.DataFrame) -> dict:
        return json.loads(df.to_json(orient="index", date_format="iso", default_handler=str))

    payload = {
        "start": str(a.start),
        "end": str(a.end),
        "initial": a.initial,
        "monthly": a.monthly,
        "rebalance": a.rebalance,
        "lump_sum": clean(a.summary_lump),
        "sip": clean(a.summary_sip),
        "trailing_cagr": clean(a.trailing),
        "rolling": clean(a.rolling_stats),
        "holdings": clean(a.holdings.assign(**{"from": a.holdings["from"].astype(str),
                                                "own_from": a.holdings["own_from"].astype(str)})),
        "notes": a.notes,
    }
    paths["json"].write_text(json.dumps(payload, indent=2))
    return paths
