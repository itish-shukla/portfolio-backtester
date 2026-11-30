"""Monthly portfolio simulation.

Everything happens at month end prices in rupees. Each month the engine values
the holdings, adds that month's contribution, and then either buys with the new
money at the target weights or, on a rebalance month, resets every holding to its
target weight.

If a holding has no price yet (it launched later than the start month), its
weight is shared among the holdings that do exist. In the month it first gets a
price, the engine sells a slice of the existing holdings pro rata and buys it at
its target weight, which is what an investor would do once the fund appeared.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

REBALANCE_STEPS = {None: 0, "none": 0, "monthly": 1, "quarterly": 3, "yearly": 12}


@dataclass
class SimResult:
    name: str
    values: pd.Series  # portfolio value at each month end, after that month's flows
    flows: pd.Series  # money added each month (positive means money in)
    holdings: pd.DataFrame  # value of each holding at each month end
    costs: float  # total trading costs paid

    @property
    def invested(self) -> pd.Series:
        return self.flows.cumsum()

    @property
    def final_value(self) -> float:
        return float(self.values.iloc[-1])

    @property
    def total_invested(self) -> float:
        return float(self.flows.sum())


def simulate(
    prices: pd.DataFrame,
    weights: pd.Series,
    *,
    initial: float = 0.0,
    monthly: float = 0.0,
    rebalance: str | None = None,
    cost_bps: pd.Series | None = None,
    name: str = "portfolio",
) -> SimResult:
    """Run the portfolio through ``prices`` (INR, one row per month).

    ``weights`` are target fractions per symbol. ``initial`` is a lump sum invested
    in the first month, ``monthly`` is added in every month including the first
    (a SIP).
    ``rebalance`` is one of none, monthly, quarterly or yearly.
    """
    if rebalance not in REBALANCE_STEPS:
        raise ValueError(f"rebalance must be one of {sorted(k for k in REBALANCE_STEPS if k)}")
    if initial <= 0 and monthly <= 0:
        raise ValueError("invest something: initial or monthly must be above zero")

    weights = weights[weights > 0]
    missing = [s for s in weights.index if s not in prices.columns]
    if missing:
        raise KeyError(f"no prices for {missing}")
    weights = weights / weights.sum()
    px_all = prices[weights.index]

    has_any = px_all.notna().any(axis=1)
    if not has_any.any():
        raise ValueError("none of the holdings has a price in this window")
    px_all = px_all.loc[has_any.idxmax():]

    bps = (cost_bps if cost_bps is not None else pd.Series(0.0, index=weights.index))
    bps = bps.reindex(weights.index).fillna(0.0).to_numpy(dtype=float) / 1e4
    step = REBALANCE_STEPS[rebalance]

    # Plain numpy inside the loop: the same steps as before, without pandas overhead.
    w_all = weights.to_numpy(dtype=float)
    px_mat = px_all.to_numpy(dtype=float)
    n_months, n_assets = px_mat.shape
    units = np.zeros(n_assets)
    prev_avail = np.zeros(n_assets, dtype=bool)
    values = np.zeros(n_months)
    flows = np.zeros(n_months)
    hold_rows = np.zeros((n_months, n_assets))
    total_cost = 0.0

    for i in range(n_months):
        px = px_mat[i]
        avail = ~np.isnan(px)
        px_safe = np.where(avail, px, 1.0)
        tw = np.where(avail, w_all, 0.0)
        tw = tw / tw.sum()

        current = np.where(avail, units * px_safe, 0.0)
        value = current.sum()
        contrib = (initial if i == 0 else 0.0) + monthly

        new_assets = avail & ~prev_avail & (i > 0)
        rebalance_due = i == 0 or (step and i % step == 0)

        if rebalance_due:
            # Move every holding to its target weight.
            target = (value + contrib) * tw
            cost = float((np.abs(target - current) * bps).sum())
            target = (value + contrib - cost) * tw
            units = np.where(avail, target / px_safe, 0.0)
        else:
            cost = 0.0
            if new_assets.any() and value > 0:
                # A holding just launched: fund it pro rata from the others.
                share = w_all[new_assets].sum() / w_all[avail].sum()
                sold = current * share
                bought = value * share * np.where(new_assets, w_all, 0.0) / w_all[new_assets].sum()
                cost = float(((sold + bought) * bps).sum())
                after = current - sold + bought
                after = after - cost * bought / bought.sum()
                units = np.where(avail, after / px_safe, 0.0)
            buy = contrib * tw
            cost += float((buy * bps).sum())
            units = units + np.where(avail, buy * (1 - bps) / px_safe, 0.0)

        total_cost += cost
        holding_values = np.where(avail, units * px_safe, 0.0)
        values[i] = holding_values.sum()
        flows[i] = contrib
        hold_rows[i] = holding_values
        prev_avail = avail | prev_avail

    idx = px_all.index
    return SimResult(
        name=name,
        values=pd.Series(values, index=idx, name=name),
        flows=pd.Series(flows, index=idx, name="flows"),
        holdings=pd.DataFrame(hold_rows, index=idx, columns=weights.index),
        costs=total_cost,
    )


def blend_weights(region_split: pd.Series, mapping: dict[str, str]) -> pd.Series:
    """Weights for a benchmark blend, for example IN share in the Nifty 50 symbol
    and US share in the S&P 500 symbol."""
    out: dict[str, float] = {}
    for region, share in region_split.items():
        if region not in mapping:
            raise KeyError(f"blend has no index for region {region}")
        out[mapping[region]] = out.get(mapping[region], 0.0) + float(share)
    w = pd.Series(out)
    return w / w.sum()
