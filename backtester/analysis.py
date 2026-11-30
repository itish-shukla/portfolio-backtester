"""Runs every strategy and benchmark and collects the numbers for the report."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import metrics as m
from .config import Portfolio
from .data import Universe, extend, window
from .engine import SimResult, blend_weights, simulate

MAIN = "My mix"
HOLD = "My mix, buy and hold"
REBAL = "My mix, {freq} rebalance"


@dataclass
class Analysis:
    portfolio: Portfolio
    universe: Universe
    prices_inr: pd.DataFrame
    start: pd.Period
    end: pd.Period
    initial: float
    monthly: float
    rebalance: str
    use_proxies: bool
    lump: dict[str, SimResult]
    sip: dict[str, SimResult]
    rf: pd.Series | None
    summary_lump: pd.DataFrame
    summary_sip: pd.DataFrame
    trailing: pd.DataFrame
    holdings: pd.DataFrame
    rolling: pd.DataFrame
    rolling_months: int
    rolling_stats: pd.DataFrame
    notes: list[str] = field(default_factory=list)

    @property
    def nifty_name(self) -> str:
        return self.portfolio.benchmarks[0].name

    @property
    def blend_name(self) -> str | None:
        return self.portfolio.blend.get("name", "Index blend") if self.portfolio.blend else None


def proxy_segments(chain: list[tuple[str, pd.Period]]) -> list[tuple[str, pd.Period]]:
    """Which stand in series fill which months, newest first, as (series, used before month)."""
    if not chain or chain[0][1] is None:
        return []
    current = chain[0][1]
    out = []
    for sym, first in chain[1:]:
        if first is not None and first < current:
            out.append((sym, current))
            current = first
    return out


def _region_split(p: Portfolio, u: Universe, weights: pd.Series) -> pd.Series:
    regions = pd.Series({s: u.region(s) for s in weights.index})
    return weights.groupby(regions).sum()


def _run_set(p, u, prices, weights, *, initial, monthly, rebalance) -> dict[str, SimResult]:
    symbols = list(prices.columns)
    costs = pd.Series({s: float(p.costs_bps.get(u.region(s), 0.0)) for s in symbols})
    out: dict[str, SimResult] = {}
    main = simulate(prices, weights, initial=initial, monthly=monthly, rebalance=rebalance, cost_bps=costs, name=MAIN)
    out[MAIN] = main
    if rebalance != "none":
        out[HOLD] = simulate(prices, weights, initial=initial, monthly=monthly, rebalance="none", cost_bps=costs, name=HOLD)
    else:
        name = REBAL.format(freq="yearly")
        out[name] = simulate(prices, weights, initial=initial, monthly=monthly, rebalance="yearly", cost_bps=costs, name=name)
    bench = {b.name: b.symbol for b in p.benchmarks}
    for name, sym in bench.items():
        out[name] = simulate(prices, pd.Series({sym: 1.0}), initial=initial, monthly=monthly,
                             rebalance="none", cost_bps=costs, name=name)
    if p.blend:
        mapping = {r: bench[n] for r, n in p.blend.items() if r != "name"}
        split = _region_split(p, u, weights)
        bw = blend_weights(split, mapping)
        name = p.blend.get("name", "Index blend")
        out[name] = simulate(prices, bw, initial=initial, monthly=monthly,
                             rebalance=rebalance if rebalance != "none" else "yearly", cost_bps=costs, name=name)
    return out


def _summary(results: dict[str, SimResult], rf: pd.Series | None, nifty: str) -> pd.DataFrame:
    nifty_r = m.twr_returns(results[nifty]) if nifty in results else None
    rows = [m.summarize(r, rf, nifty_r) for r in results.values()]
    return pd.DataFrame(rows).set_index("name")


def _holdings_table(p, u, ext, prices, main: SimResult, nifty_symbol, initial, start) -> pd.DataFrame:
    rets = prices.pct_change()
    prev = main.holdings.shift(1)
    gain = (prev * rets.reindex(columns=main.holdings.columns)).sum()
    w = p.weights
    rows = []
    for sym in w.index:
        s = prices[sym].dropna()
        r = s.pct_change().dropna()
        nr = prices[nifty_symbol].pct_change().reindex(r.index).dropna()
        own = ext.own_start.get(sym)
        rows.append({
            "symbol": sym,
            "name": p.display_name(sym) or u.name(sym),
            "region": u.region(sym),
            "weight": float(w[sym]),
            "monthly": float(next(h.amount for h in p.holdings if h.symbol == sym)) if p.uses_amounts else None,
            "from": s.index[0] if len(s) else start,
            "own_from": own,
            "cagr": m.cagr(r),
            "nifty_cagr_same_months": m.cagr(nr),
            "max_drawdown": m.max_drawdown(r),
            "contribution": float(gain.get(sym, 0.0)) / initial,
        })
    return pd.DataFrame(rows).set_index("symbol").sort_values("contribution", ascending=False)


def _trailing(p, u, prices, weights, rebalance, end, years=(1, 3, 5, 10, 15, 20)) -> pd.DataFrame:
    cols = {}
    for y in years:
        start = end - 12 * y
        if start < prices.index[0]:
            continue
        res = _run_set(p, u, prices.loc[start:end], weights, initial=100_000.0, monthly=0.0, rebalance=rebalance)
        cols[f"{y}y"] = {name: m.cagr(m.twr_returns(r)) for name, r in res.items()}
    return pd.DataFrame(cols)


def _rolling(a_main: SimResult, a_nifty: SimResult, a_sp: SimResult | None, months: int):
    series = {MAIN: m.twr_returns(a_main), "nifty": m.twr_returns(a_nifty)}
    if a_sp is not None:
        series["sp"] = m.twr_returns(a_sp)
    roll = pd.DataFrame({k: m.rolling_cagr(v, months) for k, v in series.items()}).dropna()
    return roll


def _rolling_stats(roll: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    rows = []
    for col, label in names.items():
        if col not in roll:
            continue
        s = roll[col]
        rows.append({
            "name": label,
            "windows": len(s),
            "worst": s.min() if len(s) else np.nan,
            "median": s.median() if len(s) else np.nan,
            "best": s.max() if len(s) else np.nan,
            "share_positive": (s > 0).mean() if len(s) else np.nan,
            "share_beat_nifty": (s > roll["nifty"]).mean() if len(s) and col != "nifty" else np.nan,
        })
    return pd.DataFrame(rows).set_index("name")


def run_analysis(
    p: Portfolio,
    u: Universe,
    *,
    start: str | None = None,
    end: str | None = None,
    initial: float = 100_000.0,
    monthly: float | None = None,
    rebalance: str = "yearly",
    use_proxies: bool = True,
    rolling_months: int = 12,
) -> Analysis:
    weights = p.weights
    symbols = list(dict.fromkeys(list(weights.index) + [b.symbol for b in p.benchmarks]
                                 + ([p.risk_free] if p.risk_free else [])))
    ext = extend(u, symbols, use_proxies=use_proxies)
    inr = window(ext.prices, start, end)
    held = inr[list(weights.index)]
    inr = inr.loc[held.notna().any(axis=1)]
    if len(inr) < 3:
        raise ValueError("the window needs at least three months with prices")
    s, e = inr.index[0], inr.index[-1]
    monthly = float(monthly if monthly is not None else (p.monthly_total or 10_000.0))

    rf = inr[p.risk_free].pct_change().dropna() if p.risk_free in inr.columns else None
    rf_full = rf is not None and rf.notna().sum() >= len(inr) - 1

    lump = _run_set(p, u, inr, weights, initial=initial, monthly=0.0, rebalance=rebalance)
    sip = _run_set(p, u, inr, weights, initial=0.0, monthly=monthly, rebalance=rebalance)
    nifty = p.benchmarks[0]
    sp = p.benchmarks[1].name if len(p.benchmarks) > 1 else None

    roll = _rolling(lump[MAIN], lump[nifty.name], lump.get(sp) if sp else None, rolling_months)
    roll_names = {MAIN: MAIN, "nifty": nifty.name}
    if sp:
        roll_names["sp"] = sp
    stats = _rolling_stats(roll, roll_names)
    roll = roll.rename(columns={"nifty": nifty.name, "sp": sp} if sp else {"nifty": nifty.name})

    notes = []
    for sym in weights.index:
        parts = [f"{u.name(c)} before {until.strftime('%b %Y')}"
                 for c, until in proxy_segments(ext.chain.get(sym, [])) if until > s]
        if parts:
            notes.append(f"{p.display_name(sym) or u.name(sym)}: " + ", ".join(parts) + ".")
    if not rf_full:
        notes.append("Sharpe is shown only when the liquid fund's returns cover the whole window.")

    summary_lump = _summary(lump, rf if rf_full else None, nifty.name)
    summary_sip = _summary(sip, rf if rf_full else None, nifty.name)
    if not rf_full:
        summary_lump["sharpe"] = np.nan
        summary_sip["sharpe"] = np.nan

    return Analysis(
        portfolio=p, universe=u, prices_inr=inr, start=s, end=e, initial=initial, monthly=monthly,
        rebalance=rebalance, use_proxies=use_proxies, lump=lump, sip=sip, rf=rf,
        summary_lump=summary_lump, summary_sip=summary_sip,
        trailing=_trailing(p, u, inr, weights, rebalance, e),
        holdings=_holdings_table(p, u, ext, inr, lump[MAIN], nifty.symbol, initial, s),
        rolling=roll, rolling_months=rolling_months, rolling_stats=stats, notes=notes,
    )
