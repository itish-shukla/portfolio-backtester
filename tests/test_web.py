import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from backtester.config import ROOT, load_portfolio
from backtester.data import load_universe
from backtester.web import Backtests, make_handler


@pytest.fixture(scope="module")
def backtests():
    p = load_portfolio(ROOT / "portfolio.example.json")
    return Backtests(p, load_universe(p.data_files))


def test_default_run_is_valid_json(backtests):
    d = json.loads(backtests.run({}))
    assert d["meta"]["end"] == backtests.months[-1]
    assert len(d["growth"]["x"]) == len(d["growth"]["series"][0]["values"])
    assert {r["name"] for r in d["lump"]} >= {"My mix", "Nifty 50"}
    assert {c["symbol"] for c in d["catalog"]} >= {"VOO", "QQQ", "NIFTY50_FUND"}


def test_custom_window_weights_and_rolling(backtests):
    d = json.loads(backtests.run({"start": ["2016-11"], "rebalance": ["quarterly"], "rolling": ["60"],
                                  "w": ["NIFTY50_FUND:20000,VOO:5000"]}))
    assert d["meta"]["start"] == "2016-11"
    assert d["meta"]["monthly"] == 25000
    assert d["rolling"]["months"] == 60
    assert {h["symbol"] for h in d["holdings"]} >= {"NIFTY50_FUND", "VOO"}
    assert "10y" in d["trailing"]["columns"]


def test_turning_off_proxies_starts_later(backtests):
    on = json.loads(backtests.run({"w": ["MIDCAP150_FUND:1000"]}))
    off = json.loads(backtests.run({"w": ["MIDCAP150_FUND:1000"], "proxies": ["0"]}))
    assert off["meta"]["start"] > on["meta"]["start"]


@pytest.mark.parametrize(
    "query",
    [
        {"start": ["1999-01"]},
        {"start": ["2024-01"], "end": ["2024-02"]},
        {"initial": ["-5"]},
        {"initial": ["abc"]},
        {"rebalance": ["daily"]},
        {"rolling": ["7"]},
        {"w": ["NOT_A_FUND:100"]},
        {"w": ["VOO:abc"]},
        {"w": ["VOO:0"]},
    ],
)
def test_bad_inputs_are_rejected(backtests, query):
    with pytest.raises(ValueError):
        backtests.run(query)


def test_http_server(backtests):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(backtests))
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        page = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode()
        assert "Portfolio backtester" in page
        data = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run?start=2022-11").read())
        assert data["meta"]["start"] == "2022-11"
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run?rebalance=daily")
        assert err.value.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
