import numpy as np
import pandas as pd
import pytest

from backtester import metrics as m
from backtester.engine import blend_weights, simulate


def frame(data, start="2020-01"):
    n = len(next(iter(data.values())))
    return pd.DataFrame(data, index=pd.period_range(start, periods=n, freq="M"), dtype=float)


def test_single_asset_lump_sum_tracks_the_price():
    prices = frame({"A": [100, 110, 99, 121]})
    res = simulate(prices, pd.Series({"A": 1.0}), initial=1000)
    assert res.values.tolist() == pytest.approx([1000, 1100, 990, 1210])
    assert res.total_invested == 1000


def test_weights_are_normalised():
    prices = frame({"A": [100, 200], "B": [100, 100]})
    res = simulate(prices, pd.Series({"A": 30, "B": 70}), initial=1000)
    assert res.final_value == pytest.approx(300 * 2 + 700)


def test_buy_and_hold_lets_weights_drift():
    prices = frame({"A": [100, 200, 200], "B": [100, 100, 100]})
    res = simulate(prices, pd.Series({"A": 0.5, "B": 0.5}), initial=1000, rebalance="none")
    last = res.holdings.iloc[-1]
    assert last["A"] == pytest.approx(1000)
    assert last["B"] == pytest.approx(500)


def test_monthly_rebalance_resets_weights():
    prices = frame({"A": [100, 200, 100], "B": [100, 100, 100]})
    res = simulate(prices, pd.Series({"A": 0.5, "B": 0.5}), initial=1000, rebalance="monthly")
    # Month 1: 1500 total, reset to 750/750. Month 2: A halves to 375, B stays 750.
    assert res.final_value == pytest.approx(1125)
    hold = simulate(prices, pd.Series({"A": 0.5, "B": 0.5}), initial=1000, rebalance="none")
    assert hold.final_value == pytest.approx(1000)


def test_yearly_rebalance_only_on_the_anniversary():
    n = 14
    a = [100 * (1.05 ** i) for i in range(n)]
    prices = frame({"A": a, "B": [100] * n})
    res = simulate(prices, pd.Series({"A": 0.5, "B": 0.5}), initial=1000, rebalance="yearly")
    h = res.holdings
    # Weights drift for months 1..11, reset at month 12.
    assert h.iloc[11]["A"] > h.iloc[11]["B"]
    assert h.iloc[12]["A"] == pytest.approx(h.iloc[12]["B"])


def test_sip_invests_every_month_including_the_first():
    prices = frame({"A": [10, 10, 10, 10]})
    res = simulate(prices, pd.Series({"A": 1.0}), monthly=500)
    assert res.flows.tolist() == [500, 500, 500, 500]
    assert res.final_value == pytest.approx(2000)
    assert res.invested.iloc[-1] == 2000


def test_sip_xirr_is_zero_when_prices_are_flat():
    prices = frame({"A": [10] * 13})
    res = simulate(prices, pd.Series({"A": 1.0}), monthly=1000)
    assert m.result_xirr(res) == pytest.approx(0.0, abs=1e-6)


def test_costs_are_charged_on_trades():
    prices = frame({"A": [100, 100]})
    res = simulate(prices, pd.Series({"A": 1.0}), initial=10_000, cost_bps=pd.Series({"A": 100}))
    # 1% cost on the first buy, nothing after.
    assert res.final_value == pytest.approx(10_000 * (1 - 0.01), rel=1e-4)
    assert res.costs == pytest.approx(100, rel=0.02)


def test_late_holding_is_bought_in_when_it_appears():
    prices = frame({"A": [100, 100, 100, 100], "B": [np.nan, np.nan, 50, 50]})
    res = simulate(prices, pd.Series({"A": 0.75, "B": 0.25}), initial=1000, rebalance="none")
    h = res.holdings
    assert h.iloc[0]["B"] == 0 and h.iloc[0]["A"] == pytest.approx(1000)
    assert h.iloc[2]["B"] == pytest.approx(250)
    assert h.iloc[2]["A"] == pytest.approx(750)
    assert res.final_value == pytest.approx(1000)


def test_late_holding_in_a_sip_gets_its_share_of_new_money():
    prices = frame({"A": [10, 10, 10], "B": [np.nan, 10, 10]})
    res = simulate(prices, pd.Series({"A": 0.5, "B": 0.5}), monthly=100)
    h = res.holdings
    assert h.iloc[0]["A"] == pytest.approx(100)
    # Month 1: existing 100 split 50/50 when B appears, plus 50/50 of the new 100.
    assert h.iloc[1]["A"] == pytest.approx(100)
    assert h.iloc[1]["B"] == pytest.approx(100)


def test_start_is_moved_to_first_priced_month():
    prices = frame({"A": [np.nan, 100, 110]})
    res = simulate(prices, pd.Series({"A": 1.0}), initial=1000)
    assert len(res.values) == 2
    assert res.final_value == pytest.approx(1100)


def test_bad_rebalance_option():
    prices = frame({"A": [1, 2]})
    with pytest.raises(ValueError):
        simulate(prices, pd.Series({"A": 1.0}), initial=1, rebalance="daily")


def test_missing_price_column():
    prices = frame({"A": [1, 2]})
    with pytest.raises(KeyError):
        simulate(prices, pd.Series({"Z": 1.0}), initial=1)


def test_must_invest_something():
    prices = frame({"A": [1, 2]})
    with pytest.raises(ValueError):
        simulate(prices, pd.Series({"A": 1.0}))


def test_blend_weights_follow_region_split():
    w = blend_weights(pd.Series({"IN": 0.8, "US": 0.2}), {"IN": "NIFTY", "US": "SPX"})
    assert w.to_dict() == pytest.approx({"NIFTY": 0.8, "SPX": 0.2})
