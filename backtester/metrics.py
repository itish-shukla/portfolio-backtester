"""Return and risk metrics for monthly series."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .engine import SimResult


def twr_returns(result: SimResult) -> pd.Series:
    """Time weighted monthly returns: the growth of the money already invested,
    with each month's new contribution taken out so SIPs and lump sums compare
    fairly."""
    v = result.values
    f = result.flows
    prev = v.shift(1)
    r = (v - f) / prev - 1
    return r.iloc[1:].where(prev.iloc[1:] > 0).dropna()


def growth_index(returns: pd.Series, start: float = 1.0) -> pd.Series:
    return start * (1 + returns).cumprod()


def cagr(returns: pd.Series) -> float:
    """Compound annual growth rate from monthly returns."""
    if len(returns) == 0:
        return float("nan")
    total = float((1 + returns).prod())
    return total ** (12 / len(returns)) - 1


def annual_volatility(returns: pd.Series) -> float:
    if len(returns) < 2:
        return float("nan")
    return float(returns.std(ddof=1) * np.sqrt(12))


def drawdown_series(returns: pd.Series) -> pd.Series:
    """Fall from the running peak at each month. The starting value counts as the
    first peak, so a loss in the very first month shows up."""
    idx = growth_index(returns)
    peak = idx.cummax().clip(lower=1.0)
    return idx / peak - 1


def max_drawdown(returns: pd.Series) -> float:
    dd = drawdown_series(returns)
    return float(dd.min()) if len(dd) else float("nan")


def sharpe(returns: pd.Series, rf: pd.Series | None = None) -> float:
    """Annualised Sharpe ratio from monthly returns minus the risk free return."""
    excess = returns if rf is None else (returns - rf.reindex(returns.index).fillna(0.0))
    sd = excess.std(ddof=1)
    if len(excess) < 2 or sd == 0 or np.isnan(sd):
        return float("nan")
    return float(excess.mean() / sd * np.sqrt(12))


def beta(returns: pd.Series, benchmark: pd.Series) -> float:
    a, b = returns.align(benchmark, join="inner")
    if len(a) < 2 or b.var(ddof=1) == 0:
        return float("nan")
    return float(np.cov(a, b, ddof=1)[0, 1] / b.var(ddof=1))


def rolling_return(returns: pd.Series, months: int = 12) -> pd.Series:
    """Return over each trailing window of ``months``."""
    return (1 + returns).rolling(months).apply(np.prod, raw=True).dropna() - 1


def rolling_cagr(returns: pd.Series, months: int = 12) -> pd.Series:
    """Annual growth rate over each trailing window of ``months``."""
    total = (1 + returns).rolling(months).apply(np.prod, raw=True).dropna()
    return total ** (12 / months) - 1


def _npv(rate: float, years: np.ndarray, amounts: np.ndarray) -> float:
    return float(np.sum(amounts / (1 + rate) ** years))


def xirr(dates: list[date] | pd.DatetimeIndex, amounts: list[float]) -> float:
    """Annual internal rate of return for dated cash flows.

    Money you put in is negative, money you get back is positive. Solved by
    bisection, which is slow but never diverges.
    """
    d = pd.DatetimeIndex(dates)
    a = np.asarray(amounts, dtype=float)
    if len(a) < 2 or not (a.min() < 0 < a.max()):
        return float("nan")
    years = np.asarray((d - d[0]).days, dtype=float) / 365.0
    lo, hi = -0.9999, 10.0
    f_lo, f_hi = _npv(lo, years, a), _npv(hi, years, a)
    if f_lo * f_hi > 0:
        return float("nan")
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = _npv(mid, years, a)
        if abs(f_mid) < 1e-9:
            break
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def result_xirr(result: SimResult) -> float:
    """XIRR of a simulation: every contribution out, final value back in."""
    dates = result.values.index.to_timestamp(how="end").normalize()
    amounts = list(-result.flows.values)
    amounts[-1] += result.final_value
    return xirr(dates, amounts)


def summarize(
    result: SimResult,
    rf: pd.Series | None = None,
    benchmark_returns: pd.Series | None = None,
) -> dict:
    r = twr_returns(result)
    out = {
        "name": result.name,
        "months": len(r),
        "invested": result.total_invested,
        "final_value": result.final_value,
        "cagr": cagr(r),
        "xirr": result_xirr(result),
        "volatility": annual_volatility(r),
        "max_drawdown": max_drawdown(r),
        "sharpe": sharpe(r, rf),
        "return_per_risk": (cagr(r) / annual_volatility(r)) if len(r) > 1 and annual_volatility(r) > 0 else float("nan"),
        "best_month": float(r.max()) if len(r) else float("nan"),
        "worst_month": float(r.min()) if len(r) else float("nan"),
        "costs": result.costs,
    }
    if benchmark_returns is not None:
        out["beta"] = beta(r, benchmark_returns)
    return out
