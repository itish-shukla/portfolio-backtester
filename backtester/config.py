"""Portfolio files and series metadata.

A portfolio file lists holdings by series symbol with either a monthly SIP
amount (``monthly``) or a ``weight``. Weights always come out as fractions that
add up to one. What each symbol is (its currency, region, and which series to
use before it existed) lives in a ``series.json`` next to each price file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Holding:
    symbol: str
    amount: float
    name: str | None = None


@dataclass(frozen=True)
class Benchmark:
    name: str
    symbol: str


@dataclass
class Portfolio:
    name: str
    as_of: str
    holdings: list[Holding]
    benchmarks: list[Benchmark]
    data_files: list[Path]
    blend: dict | None = None
    risk_free: str | None = None
    costs_bps: dict = field(default_factory=dict)
    uses_amounts: bool = True
    path: Path | None = None

    @property
    def weights(self) -> pd.Series:
        w = pd.Series({h.symbol: float(h.amount) for h in self.holdings})
        if (w < 0).any():
            raise ValueError("amounts and weights must be zero or positive")
        if w.sum() <= 0:
            raise ValueError("amounts must add up to more than zero")
        return w / w.sum()

    @property
    def monthly_total(self) -> float | None:
        return float(sum(h.amount for h in self.holdings)) if self.uses_amounts else None

    def with_amounts(self, amounts: dict[str, float]) -> "Portfolio":
        """A copy with different holdings, for the dashboard's editor."""
        holdings = [Holding(s, float(a), self.display_name(s)) for s, a in amounts.items() if float(a) > 0]
        if not holdings:
            raise ValueError("pick at least one holding with an amount above zero")
        copy = Portfolio(**{**self.__dict__, "holdings": holdings})
        return copy

    def display_name(self, symbol: str) -> str | None:
        for h in self.holdings:
            if h.symbol == symbol and h.name:
                return h.name
        return None

    def benchmark(self, name: str) -> Benchmark:
        for b in self.benchmarks:
            if b.name == name:
                return b
        raise KeyError(f"no benchmark called {name!r}")


def load_portfolio(path: str | Path) -> Portfolio:
    path = Path(path)
    raw = json.loads(path.read_text())
    holdings = []
    uses_amounts = all("monthly" in h for h in raw["holdings"])
    for h in raw["holdings"]:
        amount = h.get("monthly", h.get("weight"))
        if amount is None:
            raise ValueError(f"{h['symbol']} needs a monthly amount or a weight")
        holdings.append(Holding(h["symbol"], float(amount), h.get("name")))
    symbols = [h.symbol for h in holdings]
    if len(set(symbols)) != len(symbols):
        raise ValueError("each holding can appear only once")
    data = raw.get("data", ["data/series.csv"])
    base = path.parent
    files = [(base / d).resolve() if not Path(d).is_absolute() else Path(d) for d in data]
    return Portfolio(
        name=raw.get("name", "Portfolio"),
        as_of=raw.get("as_of", ""),
        holdings=holdings,
        benchmarks=[Benchmark(b["name"], b["symbol"]) for b in raw.get("benchmarks", [])],
        data_files=files,
        blend=raw.get("blend"),
        risk_free=raw.get("risk_free"),
        costs_bps=raw.get("costs_bps", {}),
        uses_amounts=uses_amounts,
        path=path,
    )


def default_portfolio_path() -> Path:
    """Your own file if you made one, otherwise the example."""
    private = ROOT / "private" / "portfolio.json"
    return private if private.exists() else ROOT / "portfolio.example.json"
