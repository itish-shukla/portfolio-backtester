"""A small local web dashboard.

    python -m backtester serve

starts a server on http://localhost:8000. The page asks it to run the backtest
for whatever window, amounts, holdings and rebalancing you pick. It uses only
the Python standard library on top of the backtester, and listens on 127.0.0.1
so nothing outside your machine can reach it.
"""

from __future__ import annotations

import json
import math
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

from . import metrics as m
from .analysis import MAIN, Analysis, run_analysis
from .config import Portfolio
from .data import Universe, extend

STATIC = Path(__file__).resolve().parent / "static"
REBALANCE = ("none", "monthly", "quarterly", "yearly")
ROLLING = (12, 36, 60, 120)


def _num(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _values(s: pd.Series) -> list:
    return [_num(v) for v in s.values]


def _months(idx) -> list[str]:
    return [str(p) for p in idx]


def _rows(df: pd.DataFrame, key: str = "name") -> list[dict]:
    out = []
    for name, r in df.iterrows():
        row = {key: name}
        for k, v in r.items():
            if isinstance(v, pd.Period):
                row[k] = str(v)
            elif isinstance(v, (bool, str)):
                row[k] = v
            elif v is None:
                row[k] = None
            else:
                row[k] = _num(v)
        out.append(row)
    return out


def _slot(a: Analysis, name: str) -> int:
    order = [MAIN, a.nifty_name, a.blend_name,
             a.portfolio.benchmarks[1].name if len(a.portfolio.benchmarks) > 1 else None]
    return order.index(name) + 1 if name in order else 0


def build_payload(a: Analysis, catalog: list[dict]) -> dict:
    p = a.portfolio
    nifty = a.nifty_name
    idx = a.lump[MAIN].values.index
    sp = p.benchmarks[1].name if len(p.benchmarks) > 1 else None
    growth_names = [n for n in (MAIN, nifty, a.blend_name, sp) if n and n in a.lump]
    growth = {
        "x": _months(idx),
        "series": [{"name": n, "slot": _slot(a, n), "values": _values(a.lump[n].values.reindex(idx))}
                   for n in growth_names],
    }
    sip_me, sip_n = a.sip[MAIN], a.sip[nifty]
    sip = {
        "x": _months(sip_me.values.index),
        "series": [
            {"name": MAIN, "slot": 1, "values": _values(sip_me.values)},
            {"name": nifty, "slot": 2, "values": _values(sip_n.values.reindex(sip_me.values.index))},
        ],
        "invested": _values(sip_me.invested),
    }
    dd = pd.DataFrame({n: m.drawdown_series(m.twr_returns(a.lump[n])) for n in (MAIN, nifty)})
    drawdown = {"x": _months(dd.index),
                "series": [{"name": n, "slot": _slot(a, n), "values": _values(dd[n])} for n in dd.columns]}
    rolling = {"x": _months(a.rolling.index), "months": a.rolling_months,
               "series": [{"name": n, "slot": _slot(a, n), "values": _values(a.rolling[n])}
                          for n in a.rolling.columns],
               "stats": _rows(a.rolling_stats)}
    trailing = {"columns": list(a.trailing.columns),
                "rows": [{"name": n, "values": [_num(a.trailing.loc[n, c]) for c in a.trailing.columns]}
                         for n in a.trailing.index]}
    holdings = a.holdings.copy()
    holdings["from"] = holdings["from"].astype(str)
    holdings["own_from"] = holdings["own_from"].astype(str)
    split: dict[str, float] = {}
    for s, v in p.weights.items():
        r = a.universe.region(s)
        split[r] = split.get(r, 0.0) + float(v)
    return {
        "meta": {
            "name": p.name, "as_of": p.as_of, "start": str(a.start), "end": str(a.end),
            "initial": a.initial, "monthly": a.monthly, "rebalance": a.rebalance,
            "proxies": a.use_proxies, "main": MAIN, "nifty": nifty, "region_split": split,
            "notes": a.notes,
        },
        "catalog": catalog,
        "lump": _rows(a.summary_lump),
        "sip_summary": _rows(a.summary_sip),
        "growth": growth, "sip": sip, "drawdown": drawdown, "rolling": rolling, "trailing": trailing,
        "holdings": _rows(holdings, key="symbol"),
    }


class Backtests:
    """Holds the saved portfolio and the price universe; caches recent runs."""

    def __init__(self, portfolio: Portfolio, universe: Universe, cache_size: int = 64):
        self.portfolio = portfolio
        self.universe = universe
        self._cache: OrderedDict[tuple, str] = OrderedDict()
        self.cache_size = cache_size
        ext = extend(universe, universe.investable, use_proxies=True)
        self.catalog = []
        for s in universe.investable:
            col = ext.prices[s].dropna()
            if col.empty:
                continue
            own = ext.own_start.get(s)
            self.catalog.append({
                "symbol": s,
                "name": portfolio.display_name(s) or universe.name(s),
                "region": universe.region(s),
                "own_from": str(own) if own is not None else None,
                "from": str(col.index[0]),
                "to": str(col.index[-1]),
                "saved": next((h.amount for h in portfolio.holdings if h.symbol == s), 0.0),
            })
        self.months = _months(ext.prices.dropna(how="all").index)

    def run(self, query: dict[str, list[str]]) -> str:
        def one(key, default=None):
            vals = query.get(key)
            return vals[0] if vals and vals[0] != "" else default

        start = one("start")
        end = one("end", self.months[-1])
        if (start and start not in self.months) or end not in self.months:
            raise ValueError("start and end must be months in the data")
        if start and (pd.Period(end, "M") - pd.Period(start, "M")).n < 2:
            raise ValueError("pick a window of at least three months")
        try:
            initial = float(one("initial", "100000"))
        except ValueError as exc:
            raise ValueError("amounts must be numbers") from exc
        if not 0 < initial <= 1e12:
            raise ValueError("the lump sum must be above zero")
        rebalance = one("rebalance", "yearly")
        if rebalance not in REBALANCE:
            raise ValueError(f"rebalance must be one of {', '.join(REBALANCE)}")
        proxies = one("proxies", "1") != "0"
        try:
            rolling = int(one("rolling", "36"))
        except ValueError as exc:
            raise ValueError("rolling must be a number of months") from exc
        if rolling not in ROLLING:
            raise ValueError(f"rolling must be one of {ROLLING}")

        portfolio = self.portfolio
        amounts = None
        raw = one("w")
        if raw:
            amounts = {}
            known = set(self.universe.investable)
            for part in raw.split(","):
                sym, _, val = part.partition(":")
                if sym not in known:
                    raise ValueError(f"unknown holding {sym}")
                try:
                    v = float(val)
                except ValueError as exc:
                    raise ValueError(f"amount for {sym} must be a number") from exc
                if not 0 <= v <= 1e12:
                    raise ValueError(f"amount for {sym} is out of range")
                amounts[sym] = v
            portfolio = portfolio.with_amounts(amounts)

        key = (start, end, initial, rebalance, proxies, rolling, tuple(sorted((amounts or {}).items())))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        a = run_analysis(portfolio, self.universe, start=start, end=end, initial=initial,
                         monthly=None, rebalance=rebalance, use_proxies=proxies, rolling_months=rolling)
        body = json.dumps(build_payload(a, self.catalog), allow_nan=False)
        self._cache[key] = body
        if len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)
        return body


def make_handler(backtests: Backtests):
    class Handler(BaseHTTPRequestHandler):
        server_version = "portfolio-backtester"

        def _send(self, status, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                self._send(HTTPStatus.OK, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/api/run":
                try:
                    body = backtests.run(parse_qs(url.query))
                except ValueError as exc:
                    self._send(HTTPStatus.BAD_REQUEST, json.dumps({"error": str(exc)}).encode(), "application/json")
                    return
                self._send(HTTPStatus.OK, body.encode(), "application/json")
            elif url.path == "/favicon.ico":
                self._send(HTTPStatus.NO_CONTENT, b"", "image/x-icon")
            else:
                self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

        def log_message(self, fmt, *args):
            pass

    return Handler


def serve(portfolio: Portfolio, universe: Universe, host: str = "127.0.0.1", port: int = 8000):
    backtests = Backtests(portfolio, universe)
    backtests.run({})
    httpd = ThreadingHTTPServer((host, port), make_handler(backtests))
    print(f"Dashboard running at http://localhost:{port}  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped")
    finally:
        httpd.server_close()
