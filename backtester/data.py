"""Price files, currency conversion and stitching in index history.

Every price file is a wide monthly CSV (a ``month`` column plus one column per
series, each in its own currency) with a ``series.json`` beside it describing
the columns. Later files win where two files have the same column.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


@dataclass
class Universe:
    prices: pd.DataFrame  # native currency, monthly
    meta: dict[str, dict] = field(default_factory=dict)
    fx_symbol: str = "USDINR"

    def name(self, symbol: str) -> str:
        return self.meta.get(symbol, {}).get("name", symbol)

    def region(self, symbol: str) -> str:
        return self.meta.get(symbol, {}).get("region", "IN")

    def currency(self, symbol: str) -> str:
        return self.meta.get(symbol, {}).get("currency", "INR")

    def proxy(self, symbol: str) -> str | None:
        return self.meta.get(symbol, {}).get("proxy")

    @property
    def investable(self) -> list[str]:
        return [c for c in self.prices.columns if c != self.fx_symbol]


def load_prices(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"month": str})
    df["month"] = pd.PeriodIndex(df["month"], freq="M")
    return df.set_index("month").sort_index().astype(float)


def load_universe(paths: list[str | Path]) -> Universe:
    prices: pd.DataFrame | None = None
    meta: dict[str, dict] = {}
    for p in paths:
        p = Path(p)
        if not p.exists():
            continue
        df = load_prices(p)
        prices = df if prices is None else df.combine_first(prices)
        side = p.with_suffix(".json")
        if side.exists():
            meta.update(json.loads(side.read_text()))
    if prices is None:
        raise FileNotFoundError(f"none of these price files exist: {[str(p) for p in paths]}")
    return Universe(prices=prices.sort_index(), meta=meta)


def fill_after_start(prices: pd.DataFrame) -> pd.DataFrame:
    """Carry the last price forward over gaps, but never before a series starts."""
    return prices.ffill().where(prices.notna().cummax())


def to_inr(universe: Universe, symbols: list[str] | None = None) -> pd.DataFrame:
    prices = fill_after_start(universe.prices)
    if universe.fx_symbol not in prices.columns:
        raise KeyError(f"price files have no {universe.fx_symbol} column")
    fx = prices[universe.fx_symbol]
    out = {}
    for s in symbols or universe.investable:
        if s not in prices.columns:
            raise KeyError(f"no prices for {s}")
        cur = universe.currency(s)
        if cur == "INR":
            out[s] = prices[s]
        elif cur == "USD":
            out[s] = prices[s] * fx
        else:
            raise ValueError(f"unsupported currency {cur} for {s}")
    return pd.DataFrame(out, index=prices.index)


def splice(series: pd.Series, proxy: pd.Series) -> pd.Series:
    """Fill the months before ``series`` starts with ``proxy``'s moves.

    The proxy is scaled so the two meet in the series' first month, so only the
    proxy's returns are used, never its level. Without a shared month nothing is
    filled.
    """
    first = series.first_valid_index()
    if first is None:
        return proxy.copy()
    if first not in proxy.index or pd.isna(proxy.get(first)):
        return series
    scale = series[first] / proxy[first]
    before = proxy.loc[: first - 1] * scale
    return series.combine_first(before)


@dataclass
class Extended:
    prices: pd.DataFrame  # INR, with history stitched in where allowed
    own_start: dict[str, pd.Period]  # first month of each symbol's own data
    chain: dict[str, list[tuple[str, pd.Period]]]  # (series, first month) from newest to oldest


def extend(universe: Universe, symbols: list[str], use_proxies: bool = True) -> Extended:
    """INR prices for ``symbols``, each stitched to its proxy chain when asked."""
    needed: set[str] = set()
    for s in symbols:
        cur = s
        while cur and cur not in needed:
            needed.add(cur)
            cur = universe.proxy(cur) if use_proxies else None
    inr = to_inr(universe, sorted(needed))

    cache: dict[str, pd.Series] = {}
    chains: dict[str, list[tuple[str, pd.Period]]] = {}

    def build(sym: str, seen: tuple = ()) -> pd.Series:
        if sym in cache:
            return cache[sym]
        if sym in seen:
            raise ValueError(f"proxy loop at {sym}")
        own = inr[sym]
        p = universe.proxy(sym) if use_proxies else None
        out = splice(own, build(p, seen + (sym,))) if p else own
        cache[sym] = out
        chain = [(sym, own.first_valid_index())]
        if p:
            chain += chains.get(p, [])
        chains[sym] = chain
        return out

    data = {s: build(s) for s in symbols}
    own = {s: inr[s].first_valid_index() for s in symbols}
    return Extended(prices=pd.DataFrame(data, index=inr.index), own_start=own, chain=chains)


def window(prices: pd.DataFrame, start: str | None, end: str | None) -> pd.DataFrame:
    s = pd.Period(start, freq="M") if start else prices.index[0]
    e = pd.Period(end, freq="M") if end else prices.index[-1]
    return prices.loc[s:e]


def biweekly_to_monthly(bars: pd.DataFrame, close_offset_days: int = 11) -> pd.Series:
    """Two week bars labelled with their starting Monday close on the Friday
    eleven days later; keep the last close in each month."""
    df = bars.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.drop_duplicates("ts", keep="last").sort_values("ts")
    closes = pd.Series(df["lp"].astype(float).values, index=df["ts"] + pd.Timedelta(days=close_offset_days))
    closes.index = closes.index.to_period("M")
    return closes.groupby(level=0).last()


def daily_to_monthly(series: pd.Series) -> pd.Series:
    s = series.dropna().sort_index()
    s.index = pd.DatetimeIndex(s.index).to_period("M")
    return s.groupby(level=0).last()
