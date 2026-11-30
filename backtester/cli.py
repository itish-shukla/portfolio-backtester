"""Command line entry point.

Every option is a single letter so commands stay short:

    python -m backtester run
    python -m backtester run -s 2023-11 -m 25000 -r quarterly
    python -m backtester fetch -o data/live/prices_monthly.csv
    python -m backtester run -d data/live/prices_monthly.csv
    python -m backtester serve
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import default_portfolio_path, load_portfolio
from .data import load_universe

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "results"


def _common(p: argparse.ArgumentParser):
    p.add_argument("-c", dest="config", default=None,
                   help="portfolio JSON (default: private/portfolio.json if it exists, else the example)")
    p.add_argument("-d", dest="data", action="append", default=[],
                   help="extra monthly price CSV, may repeat; later files win")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="backtester",
        description="Replay a portfolio's weights over past years and compare with index funds.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the backtest and write results")
    _common(run)
    run.add_argument("-s", dest="start", default=None, help="first month, YYYY-MM")
    run.add_argument("-e", dest="end", default=None, help="last month, YYYY-MM")
    run.add_argument("-y", dest="years", type=int, default=None, help="last N years instead of a start month")
    run.add_argument("-i", dest="initial", type=float, default=100_000, help="lump sum in rupees")
    run.add_argument("-m", dest="monthly", type=float, default=None,
                     help="monthly SIP in rupees (default: the total of the portfolio's amounts)")
    run.add_argument("-r", dest="rebalance", default="yearly",
                     choices=["none", "monthly", "quarterly", "yearly"], help="how often to reset weights")
    run.add_argument("-w", dest="rolling", type=int, default=36, choices=[12, 36, 60, 120],
                     help="rolling window in months")
    run.add_argument("-x", dest="no_proxies", action="store_true", help="use only each fund's own history")
    run.add_argument("-o", dest="out", default=str(DEFAULT_OUT), help="output folder")
    run.add_argument("-n", dest="no_charts", action="store_true", help="skip the charts")

    web = sub.add_parser("serve", help="open the interactive dashboard on localhost")
    _common(web)
    web.add_argument("-p", dest="port", type=int, default=8000, help="port, default 8000")

    fetch = sub.add_parser("fetch", help="download fresh prices from mfapi.in and Yahoo Finance")
    _common(fetch)
    fetch.add_argument("-s", dest="start", default="2005-01", help="first month, YYYY-MM")
    fetch.add_argument("-o", dest="out", default=str(ROOT / "data" / "live" / "series.csv"), help="where to save")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    portfolio = load_portfolio(args.config or default_portfolio_path())
    files = list(portfolio.data_files) + [Path(d) for d in args.data]
    universe = load_universe(files)

    if args.command == "fetch":
        from .fetch import fetch_prices

        prices = fetch_prices(universe, start=args.start)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        prices.to_csv(out, float_format="%.6g")
        print(f"Saved {len(prices)} months for {prices.shape[1]} series to {out}")
        print(f"Use it with: python -m backtester run -d {out}")
        return 0

    if args.command == "serve":
        from .web import serve

        serve(portfolio, universe, port=args.port)
        return 0

    from .analysis import run_analysis
    from .report import markdown, write_all

    start = args.start
    if args.years:
        import pandas as pd

        last = pd.Period(args.end, "M") if args.end else universe.prices.index[-1]
        start = str(last - 12 * args.years)
    a = run_analysis(
        portfolio, universe, start=start, end=args.end, initial=args.initial, monthly=args.monthly,
        rebalance=args.rebalance, use_proxies=not args.no_proxies, rolling_months=args.rolling,
    )
    out = Path(args.out)
    write_all(a, out)
    if not args.no_charts:
        from .charts import draw_all

        draw_all(a, out)
    print(markdown(a))
    print(f"Results written to {out}")
    return 0
