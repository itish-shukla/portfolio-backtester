"""Replay a portfolio's current weights over past years and compare it with index funds."""

from .analysis import run_analysis
from .config import load_portfolio
from .data import load_prices
from .engine import simulate

__all__ = ["load_portfolio", "load_prices", "run_analysis", "simulate"]
__version__ = "0.1.0"
