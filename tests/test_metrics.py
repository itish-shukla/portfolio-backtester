import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backtester import metrics as m
from backtester.engine import SimResult


def months(n, start="2020-01"):
    return pd.period_range(start, periods=n, freq="M")


def test_cagr_of_steady_one_percent_a_month():
    r = pd.Series([0.01] * 24, index=months(24))
    assert m.cagr(r) == pytest.approx(1.01 ** 12 - 1)


def test_cagr_of_empty_series_is_nan():
    assert math.isnan(m.cagr(pd.Series([], dtype=float)))


def test_max_drawdown_counts_the_starting_value_as_a_peak():
    # 100 -> 90 -> 99 -> 81 -> 120
    r = pd.Series([-0.10, 0.10, -0.181818181818, 120 / 81 - 1], index=months(4))
    assert m.max_drawdown(r) == pytest.approx(-0.19, abs=1e-6)


def test_drawdown_is_zero_when_always_rising():
    r = pd.Series([0.02, 0.01, 0.03], index=months(3))
    assert (m.drawdown_series(r) == 0).all()


def test_volatility_is_annualised():
    r = pd.Series([0.01, -0.01] * 6, index=months(12))
    assert m.annual_volatility(r) == pytest.approx(r.std(ddof=1) * np.sqrt(12))


def test_sharpe_uses_excess_return():
    r = pd.Series([0.02, 0.01, 0.03, 0.00], index=months(4))
    rf = pd.Series([0.005] * 4, index=months(4))
    ex = r - rf
    assert m.sharpe(r, rf) == pytest.approx(ex.mean() / ex.std(ddof=1) * np.sqrt(12))


def test_sharpe_of_flat_series_is_nan():
    r = pd.Series([0.01] * 6, index=months(6))
    assert math.isnan(m.sharpe(r))


def test_beta_of_double_leverage_is_two():
    b = pd.Series([0.01, -0.02, 0.03, 0.00, -0.01], index=months(5))
    assert m.beta(2 * b, b) == pytest.approx(2.0)


def test_xirr_simple_year():
    rate = m.xirr([date(2021, 1, 1), date(2022, 1, 1)], [-100, 110])
    assert rate == pytest.approx(0.10, abs=1e-6)


def test_xirr_matches_known_sip():
    # 12 monthly payments of 1000, each growing at 1% a month until the last date.
    dates = pd.date_range("2021-01-31", periods=12, freq="ME")
    amounts = [-1000.0] * 12
    final = sum(1000 * 1.01 ** (11 - i) for i in range(12))
    amounts[-1] += final
    rate = m.xirr(dates, amounts)
    # Monthly 1% is about 12.7% a year; day count makes it a touch different.
    assert rate == pytest.approx(1.01 ** 12 - 1, abs=0.01)


def test_xirr_needs_both_signs():
    assert math.isnan(m.xirr([date(2021, 1, 1), date(2022, 1, 1)], [-100, -10]))


def test_twr_removes_contributions():
    idx = months(3)
    # 1000 in, grows 10%, then 1000 more added and the whole thing flat.
    values = pd.Series([1000.0, 1100.0 + 1000.0, 2100.0], index=idx)
    flows = pd.Series([1000.0, 1000.0, 0.0], index=idx)
    res = SimResult("x", values, flows, pd.DataFrame(index=idx), 0.0)
    r = m.twr_returns(res)
    assert r.tolist() == pytest.approx([0.10, 0.0])


def test_rolling_return_window():
    r = pd.Series([0.01] * 14, index=months(14))
    roll = m.rolling_return(r, 12)
    assert len(roll) == 3
    assert roll.iloc[0] == pytest.approx(1.01 ** 12 - 1)
