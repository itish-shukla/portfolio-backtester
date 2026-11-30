# Data

`series.csv` holds one row per month from November 2005 to November 2026 and one column per series, each in its own currency. An empty cell means no price that month. `series.json` describes every column: name, currency, region, the `proxy` used before it existed, its source, and a `live` source for `python -m backtester fetch`.

| Column | What it is | Source |
|:-|:-|:-|
| NIFTY50_INDEX | Nifty 50 price index | Tickertape index chart, last weekly close of each month (January 2018 is missing and carried forward) |
| MIDCAP150_INDEX | Nifty Midcap 150 price index | Tickertape index chart, last weekly close of each month |
| SMALLCAP250_INDEX | Nifty Smallcap 250 price index | Tickertape index chart, from January 2019 |
| SMALLCAP100_INDEX | Nifty Smallcap 100 price index | Tickertape index chart, April 2016 to January 2019 |
| NIFTY50_FUND | UTI Nifty 50 Index Fund NAV | Tickertape fund chart, month end |
| MIDCAP150_FUND | Motilal Oswal Nifty Midcap 150 Index Fund NAV | Tickertape fund chart, month end |
| SMALLCAP250_FUND | Nippon India Nifty Smallcap 250 Index Fund NAV | Tickertape fund chart, month end |
| GOLD_USD | Gold, dollars per ounce | datasets/gold-prices monthly series on GitHub |
| GOLD_ETF | ICICI Prudential Gold ETF | Tickertape ETF chart, month end |
| SILVER_USD | COMEX silver futures | Yahoo Finance monthly closes via Firecrawl; a few months are missing and carried forward |
| SILVER_ETF | ICICI Prudential Silver ETF | Tickertape ETF chart, month end |
| SP500_TR | S&P 500 total return, built from monthly average prices plus dividends | Shiller data, datasets/s-and-p-500 on GitHub |
| VOO | Vanguard S&P 500 ETF, adjusted for dividends | Tickertape US chart; two week bars, last close in each month |
| NASDAQ100_INDEX | Nasdaq 100 price index | FRED series NASDAQ100, month end |
| QQQ | Invesco QQQ Trust, adjusted for dividends | Tickertape US chart; two week bars, last close in each month |
| LIQUID_FUND | Axis Liquid Fund NAV, used as the risk free rate | Tickertape fund chart |
| USDINR | Rupees per US dollar | US Federal Reserve H.10 via datasets/exchange-rates on GitHub |

`live/` is created by the fetch command and is not committed.
