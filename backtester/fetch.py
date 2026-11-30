"""Download fresh monthly prices from public sources.

Indian mutual funds come from mfapi.in (AMFI NAV history). ETFs, US stocks and
the USD/INR rate come from Yahoo Finance through the yfinance package. The output
has the same shape as data/snapshot/prices_monthly.csv, so the backtest runs on
either file.
"""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

import pandas as pd

from .data import daily_to_monthly

MFAPI = "https://api.mfapi.in"
_EXCLUDE = ("idcw", "dividend", "bonus", "payout", "reinvest")


def _session(session=None):
    if session is not None:
        return session
    import requests

    s = requests.Session()
    s.headers["User-Agent"] = "portfolio-backtester"
    return s


def mfapi_search(query: str, session=None) -> list[dict]:
    s = _session(session)
    resp = s.get(f"{MFAPI}/mf/search", params={"q": query}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def pick_scheme(results: Iterable[dict], plan: str = "direct") -> dict:
    """Choose the growth option of the requested plan from mfapi search results."""
    plan = plan.lower()
    other = "regular" if plan == "direct" else "direct"
    candidates = []
    for r in results:
        name = str(r.get("schemeName", "")).lower()
        if "growth" not in name or any(word in name for word in _EXCLUDE):
            continue
        if plan == "direct" and "direct" not in name:
            continue
        if other in name:
            continue
        candidates.append(r)
    if not candidates:
        raise LookupError("no growth scheme of the requested plan in the search results")
    return min(candidates, key=lambda r: len(str(r["schemeName"])))


def parse_mfapi_nav(payload: dict) -> pd.Series:
    """mfapi returns NAVs newest first with dates like 27-11-2026."""
    rows = payload.get("data", [])
    if not rows:
        raise ValueError("mfapi returned no NAV history")
    dates = [datetime.strptime(r["date"], "%d-%m-%Y") for r in rows]
    navs = [float(r["nav"]) for r in rows]
    return pd.Series(navs, index=pd.DatetimeIndex(dates)).sort_index()


def mfapi_nav_history(code: int | str, session=None) -> pd.Series:
    s = _session(session)
    resp = s.get(f"{MFAPI}/mf/{code}", timeout=60)
    resp.raise_for_status()
    return parse_mfapi_nav(resp.json())


def yahoo_history(tickers: list[str], start: str) -> pd.DataFrame:
    """Daily closes adjusted for splits and dividends."""
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("Live fetch needs yfinance: pip install yfinance") from exc
    df = yf.download(tickers, start=start, auto_adjust=True, progress=False)["Close"]
    if isinstance(df, pd.Series):
        df = df.to_frame(tickers[0])
    return df


def fetch_prices(universe, start: str = "2005-01", session=None, log=print) -> pd.DataFrame:
    """Fresh monthly prices for every series whose metadata names a live source.

    In series.json a series can carry ``"live": {"yahoo": "VOO"}`` or
    ``"live": {"mfapi": "Fund name", "plan": "direct"}`` (or ``"mfapi_code"``).
    """
    start_day = pd.Period(start, freq="M").to_timestamp().strftime("%Y-%m-%d")
    cols: dict[str, pd.Series] = {}
    yahoo = {s: m["live"]["yahoo"] for s, m in universe.meta.items() if "yahoo" in m.get("live", {})}
    if yahoo:
        log(f"Yahoo Finance: {', '.join(sorted(set(yahoo.values())))}")
        daily = yahoo_history(sorted(set(yahoo.values())), start_day)
        for sym, ticker in yahoo.items():
            if ticker in daily.columns:
                cols[sym] = daily_to_monthly(daily[ticker])
    for sym, m in universe.meta.items():
        live = m.get("live", {})
        if "mfapi" not in live and "mfapi_code" not in live:
            continue
        code = live.get("mfapi_code")
        if code is None:
            scheme = pick_scheme(mfapi_search(live["mfapi"], session), live.get("plan", "direct"))
            code = scheme["schemeCode"]
            log(f"mfapi: {m.get('name', sym)} matched {scheme['schemeName']} ({code})")
        nav = mfapi_nav_history(code, session)
        cols[sym] = daily_to_monthly(nav[nav.index >= start_day])
    if not cols:
        raise ValueError("no series has a live source in its series.json")
    wide = pd.DataFrame(cols)
    wide.index.name = "month"
    # The newest row holds the latest price, which is mid month if the month is not over.
    return wide.sort_index()
