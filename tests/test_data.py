import json

import numpy as np
import pandas as pd
import pytest

from backtester.data import (
    Universe,
    biweekly_to_monthly,
    daily_to_monthly,
    extend,
    fill_after_start,
    load_universe,
    splice,
    to_inr,
    window,
)
from backtester.config import ROOT


def months(n, start="2024-01"):
    return pd.period_range(start, periods=n, freq="M")


def test_biweekly_labels_move_to_the_friday_close():
    bars = pd.DataFrame({"ts": ["2026-10-05", "2026-10-19", "2026-11-02", "2026-11-16"], "lp": [10.0, 11.0, 12.0, 13.0]})
    monthly = biweekly_to_monthly(bars)
    assert monthly[pd.Period("2026-10", "M")] == 11.0
    assert monthly[pd.Period("2026-11", "M")] == 13.0


def test_daily_to_monthly_takes_the_last_day():
    s = pd.Series([1.0, 2.0, 3.0], index=pd.to_datetime(["2024-01-02", "2024-01-31", "2024-02-01"]))
    assert daily_to_monthly(s).tolist() == [2.0, 3.0]


def test_fill_after_start_never_fills_before_launch():
    df = pd.DataFrame({"A": [np.nan, 5, np.nan, 7]}, index=months(4))
    out = fill_after_start(df)
    assert np.isnan(out.iloc[0, 0])
    assert out["A"].tolist()[1:] == [5, 5, 7]


def test_to_inr_converts_only_usd_series():
    prices = pd.DataFrame({"VOO": [10.0, 11.0], "FUND": [100.0, 101.0], "USDINR": [80.0, 90.0]}, index=months(2))
    u = Universe(prices, {"VOO": {"currency": "USD"}, "FUND": {"currency": "INR"}})
    out = to_inr(u)
    assert out["VOO"].tolist() == [800.0, 990.0]
    assert out["FUND"].tolist() == [100.0, 101.0]


def test_splice_uses_only_the_proxys_moves():
    fund = pd.Series([np.nan, np.nan, 50.0, 55.0], index=months(4))
    index = pd.Series([1000.0, 1100.0, 1000.0, 1200.0], index=months(4))
    out = splice(fund, index)
    assert out.tolist() == pytest.approx([50.0, 55.0, 50.0, 55.0])


def test_splice_needs_a_shared_month():
    fund = pd.Series([np.nan, np.nan, 50.0], index=months(3))
    index = pd.Series([1000.0, 1100.0, np.nan], index=months(3))
    assert splice(fund, index).isna().sum() == 2


def test_extend_follows_the_chain_and_can_be_switched_off():
    prices = pd.DataFrame({
        "FUND": [np.nan, np.nan, np.nan, 10.0, 11.0],
        "IDX": [np.nan, 200.0, 220.0, 200.0, 220.0],
        "OLD": [50.0, 50.0, 55.0, np.nan, np.nan],
        "USDINR": [80.0] * 5,
    }, index=months(5))
    meta = {"FUND": {"proxy": "IDX"}, "IDX": {"proxy": "OLD"}, "OLD": {}}
    u = Universe(prices, meta)
    ext = extend(u, ["FUND"])
    assert ext.prices["FUND"].tolist() == pytest.approx([10.0, 10.0, 11.0, 10.0, 11.0])
    assert ext.own_start["FUND"] == pd.Period("2024-04", "M")
    off = extend(u, ["FUND"], use_proxies=False)
    assert off.prices["FUND"].isna().sum() == 3


def test_window_is_inclusive():
    df = pd.DataFrame({"A": range(6)}, index=months(6))
    assert len(window(df, "2024-02", "2024-04")) == 3


def test_public_data_loads_and_every_proxy_exists():
    u = load_universe([ROOT / "data" / "series.csv"])
    assert isinstance(u.prices.index, pd.PeriodIndex)
    assert u.prices.index.is_monotonic_increasing and u.prices.index.is_unique
    assert u.prices.min().min() > 0
    for sym, m in u.meta.items():
        assert sym in u.prices.columns, sym
        if "proxy" in m:
            assert m["proxy"] in u.prices.columns, sym
    meta = json.loads((ROOT / "data" / "series.json").read_text())
    assert set(meta) == set(u.prices.columns)


def test_proxied_series_reach_back_at_least_twenty_years():
    u = load_universe([ROOT / "data" / "series.csv"])
    ext = extend(u, ["NIFTY50_FUND", "MIDCAP150_FUND", "SMALLCAP250_FUND", "GOLD_ETF", "VOO", "QQQ"])
    last = ext.prices.index[-1]
    for col in ext.prices.columns:
        first = ext.prices[col].first_valid_index()
        assert first <= last - 12 * 20, (col, first)
