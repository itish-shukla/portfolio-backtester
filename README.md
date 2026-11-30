# Portfolio backtester

Would a mix of funds have beaten the index? This tool replays a portfolio's split month by month over as much as twenty years and puts it next to plain index funds: the Nifty 50, the S&P 500, the Nasdaq 100, and an index fund version of the same India and US split.

It runs a lump sum and a monthly SIP side by side, converts US holdings to rupees each month, and reports CAGR, XIRR, volatility, drawdowns, rolling returns over 1, 3, 5 or 10 years, and what each holding added. A local dashboard lets you change the timeline, the amounts and the holdings and see every number update.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard_dark.png">
  <img alt="The dashboard with timeline buttons, the holdings editor, headline numbers and the growth chart" src="docs/dashboard_light.png">
</picture>

## Quick start

Needs Python 3.10 or newer.

```bash
pip install -r requirements.txt
python -m backtester serve
```

Open http://localhost:8000. The page runs on your machine only (it listens on 127.0.0.1).

* **Timeline:** buttons for 1, 3, 5, 10, 15 and 20 years, or pick any start and end month.
* **Holdings:** change the monthly amount of any holding, remove one, or add any series in the data. The split sets the weights.
* **Rolling returns:** choose a 1, 3, 5 or 10 year window to see the worst, typical and best stretch.
* **Rebalancing:** never, monthly, quarterly or yearly.
* **Index history:** on by default; switch it off to use only each fund's own prices.

The same numbers are available without the browser:

```bash
python -m backtester run -y 10            # last 10 years
python -m backtester run -s 2008-01 -r none -w 60
```

That prints the report and writes `summary.md`, `summary.json`, `timeseries.csv` and light and dark charts to `results/`. Every option is a single letter; `python -m backtester run -h` lists them.

## Use your own portfolio

Your own holdings never need to be committed. Make a `private` folder (it is in `.gitignore`), copy `portfolio.example.json` into it as `private/portfolio.json`, and list your SIP amounts:

```json
{"symbol": "NIFTY50_FUND", "monthly": 15000},
{"symbol": "VOO", "monthly": 10000}
```

When `private/portfolio.json` exists, the dashboard and the command line use it; otherwise they use the example. To add funds that are not in the shared data, put their monthly prices in `private/series.csv` and describe them in `private/series.json` (name, currency, region and an optional `proxy`), then add `"data": ["../data/series.csv", "series.csv"]` to your portfolio file.

## Example: 20 years of a made up SIP

The example puts ₹50,000 a month into a Nifty 50 index fund, a midcap 150 index fund, a smallcap 250 index fund, a gold ETF, VOO and QQQ, reset to its weights every year. It is only there to show the output.

* **Lump sum:** the mix grew 14.6% a year against 10.1% for the Nifty 50, so it beat the index by 4.6 percentage points a year.
* **Monthly SIP:** XIRR 15.7% against 11.0% for the same SIP into the Nifty 50, so it beat the index by 4.7 percentage points a year.
* **Against an index fund version of the same India and US split (Index blend):** 14.6% versus 12.0% a year.
* **Risk:** worst fall from a peak was −44.0% for the mix and −54.7% for the Nifty 50. Yearly volatility 14.4% versus 19.8%.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/example/growth_dark.png">
  <img alt="Growth of one lakh rupees in the example mix against the Nifty 50, an index blend and the S&P 500 from 2006 to 2026" src="docs/example/growth_light.png">
</picture>

### Trailing returns

| Strategy | 1y CAGR | 3y CAGR | 5y CAGR | 10y CAGR | 15y CAGR | 20y CAGR |
|:-|-:|-:|-:|-:|-:|-:|
| My mix | 3.5% | 16.2% | 14.4% | 16.6% | 16.5% | 14.6% |
| My mix, buy and hold | 3.5% | 16.2% | 14.1% | 16.3% | 16.6% | 13.7% |
| Nifty 50 | −1.5% | 9.4% | 9.6% | 12.7% | 12.3% | 10.1% |
| S&P 500 | 10.4% | 22.7% | 15.2% | 18.0% | 19.0% | 14.7% |
| Nasdaq 100 | 8.9% | 23.8% | 15.3% | 22.3% | 22.4% | 18.7% |
| Index blend | 2.1% | 13.3% | 11.4% | 14.4% | 14.5% | 12.0% |

### Rolling 3 year returns

| Strategy | Windows | Worst | Median | Best | Positive | Beat Nifty 50 |
|:-|-:|-:|-:|-:|-:|-:|
| My mix | 205 | 2.2% | 16.2% | 29.2% | 100% | 94% |
| Nifty 50 | 205 | −1.9% | 11.1% | 26.7% | 98% | n/a |
| S&P 500 | 205 | −5.5% | 17.3% | 33.2% | 94% | 77% |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/example/rolling_dark.png">
  <img alt="Rolling three year return of the example mix, the Nifty 50 and the S&P 500" src="docs/example/rolling_light.png">
</picture>

The full example report is in [`docs/example/summary.md`](docs/example/summary.md).

## How it works

Everything runs on month end prices in rupees.

1. **Contributions.** The lump sum goes in the first month; the SIP goes in every month. New money is split by the target weights.
2. **Rebalancing.** In a rebalance month every holding is reset to its weight, paying trading costs on the amount moved (0.18% each way on US holdings by default).
3. **Index history.** Most funds are younger than twenty years. Each series can name a `proxy`, and before the series' first price the engine uses the proxy's monthly moves, scaled so the two meet. Proxies chain, so a small cap fund can fall back to the Nifty Smallcap 250, then the Smallcap 100, then the Midcap 150.
4. **Late starts.** With index history off, a holding without prices yet has its weight shared by the others and is bought in when it appears.
5. **Returns.** CAGR, volatility, drawdown, beta and rolling returns use time weighted monthly returns, so lump sums and SIPs compare fairly. XIRR uses the dated cash flows. Return per risk is CAGR divided by volatility. Sharpe uses a liquid fund as the risk free rate and is shown only when that data covers the window.

### The shared data

| Series | Own data | Before that |
|:-|:-|:-|
| Nifty 50 index fund | Nov 2021 | Nifty 50 index from Nov 2005 |
| Nifty Midcap 150 index fund | Dec 2021 | Nifty Midcap 150 index from Aug 2006 |
| Nifty Smallcap 250 index fund | Dec 2021 | Smallcap 250 index from Jan 2019, Smallcap 100 from Apr 2016, Midcap 150 before that |
| Gold ETF | Dec 2021 | Gold in dollars from Nov 2005 |
| Silver ETF | Jan 2022 | Silver futures from Jun 2006 |
| VOO | Nov 2021 | S&P 500 total return from Nov 2005 |
| QQQ | Nov 2021 | Nasdaq 100 index from Nov 2005 |

Sources are in [`data/README.md`](data/README.md).

## Read this before trusting it

* **Proxies are approximations.** Before November 2021 the Indian lines are price indices, which leave out dividends (roughly one percentage point a year or more for the Nifty 50), and a real fund would also have charged fees. The small cap series uses midcap history before April 2016. The S&P 500 and gold proxies are built from monthly average prices, which smooth out some volatility.
* **Hindsight.** A portfolio chosen today, out of funds that did well, will look good on the past. Treat the result as a description of what the categories did, not a forecast.
* **No taxes.** Selling to rebalance would trigger capital gains tax. Fund expense ratios are inside the NAVs.
* **Monthly data** hides dips inside a month, so real drawdowns were somewhat deeper.

## Fresh prices

The shared data ends in November 2026. On a machine with internet access:

```bash
pip install yfinance
python -m backtester fetch
python -m backtester serve -d data/live/series.csv
```

`fetch` pulls every series that has a `live` source in its `series.json`: mutual fund NAVs from mfapi.in (matched to the Direct Growth plan by name, or pinned with `mfapi_code`) and ETFs, indices, US prices and USD/INR from Yahoo Finance. Fresh prices take priority over the shared file where both exist.

## Tests

```bash
pip install pytest
python -m pytest -q
```

The tests cover the metrics, the engine (drift, rebalancing, SIPs, costs, late starts), splicing in index history, the report, the dashboard server, a check that the Nifty fund matches its published five year return, and a check that nothing in `private/` is tracked by git.

## Layout

```
backtester/
  config.py     portfolio files and weights
  data.py       price files, currency conversion, index history
  engine.py     the monthly simulation
  metrics.py    CAGR, XIRR, volatility, drawdown, rolling returns
  analysis.py   runs every strategy and benchmark
  report.py     markdown, JSON and CSV output
  charts.py     light and dark charts
  web.py        local dashboard server
  static/       dashboard page
  fetch.py      fresh prices from mfapi.in and Yahoo Finance
  cli.py        command line
data/           shared monthly prices and their descriptions
docs/           screenshots and the example report
portfolio.example.json
```

Not investment advice.
