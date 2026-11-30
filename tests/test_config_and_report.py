import json
import subprocess

import pytest

from backtester.analysis import MAIN, proxy_segments, run_analysis
from backtester.config import ROOT, load_portfolio
from backtester.data import load_universe
from backtester.report import markdown, pct, rupees

import pandas as pd


@pytest.fixture(scope="module")
def example():
    p = load_portfolio(ROOT / "portfolio.example.json")
    return p, load_universe(p.data_files)


def test_amounts_become_weights(example):
    p, _ = example
    assert p.weights.sum() == pytest.approx(1.0)
    assert p.monthly_total == sum(h.amount for h in p.holdings)


def test_with_amounts_replaces_holdings(example):
    p, _ = example
    q = p.with_amounts({"NIFTY50_FUND": 1000, "VOO": 3000, "QQQ": 0})
    assert q.weights.to_dict() == pytest.approx({"NIFTY50_FUND": 0.25, "VOO": 0.75})
    with pytest.raises(ValueError):
        p.with_amounts({"VOO": 0})


def test_every_holding_and_benchmark_has_data(example):
    p, u = example
    for sym in [h.symbol for h in p.holdings] + [b.symbol for b in p.benchmarks] + [p.risk_free]:
        assert sym in u.prices.columns, sym


def test_full_run_on_example(example):
    p, u = example
    a = run_analysis(p, u, start="2016-11", rolling_months=36)
    assert a.summary_lump.loc[MAIN, "final_value"] > 0
    assert a.monthly == p.monthly_total
    assert {"1y", "3y", "5y", "10y"} <= set(a.trailing.columns)
    total_gain = a.lump[MAIN].final_value / a.initial - 1
    assert a.holdings["contribution"].sum() == pytest.approx(total_gain, abs=0.02)
    assert a.rolling_stats.loc[MAIN, "windows"] == len(a.rolling)
    text = markdown(a)
    assert "Nifty 50" in text and "Rolling 3 year" in text
    assert "\u2014" not in text and "-" * 2 not in text


def test_nifty_fund_matches_published_five_year_return(example):
    # Tickertape listed the UTI Nifty 50 Index Fund at a 9.5% five year CAGR in late Nov 2026.
    p, u = example
    a = run_analysis(p, u, start="2021-11")
    assert a.summary_lump.loc["Nifty 50", "cagr"] == pytest.approx(0.095, abs=0.005)


def test_proxy_segments_skip_stand_ins_that_start_later():
    chain = [("FUND", pd.Period("2021-11", "M")), ("IDXFUND", pd.Period("2021-12", "M")),
             ("IDX", pd.Period("2019-01", "M")), ("OLD", pd.Period("2006-08", "M"))]
    assert proxy_segments(chain) == [("IDX", pd.Period("2021-11", "M")), ("OLD", pd.Period("2019-01", "M"))]


def test_private_folder_is_never_committed():
    ignored = (ROOT / ".gitignore").read_text().split()
    assert "private/" in ignored
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout
    assert "private/" not in tracked


def test_formatting_helpers():
    assert rupees(1234567) == "₹12,34,567"
    assert pct(-0.123) == "−12.3%"
    assert pct(0.05, signed=True) == "+5.0%"
    assert pct(-0.0001) == "0.0%"
