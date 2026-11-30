import pandas as pd
import pytest

from backtester.fetch import parse_mfapi_nav, pick_scheme

SEARCH = [
    {"schemeCode": 1, "schemeName": "Example Small Cap Fund Regular Plan Growth"},
    {"schemeCode": 2, "schemeName": "Example Small Cap Fund Direct Plan IDCW"},
    {"schemeCode": 3, "schemeName": "Example Small Cap Fund Direct Plan Growth"},
    {"schemeCode": 4, "schemeName": "Example Small Cap Fund Regular Plan IDCW"},
]


def test_pick_direct_growth():
    assert pick_scheme(SEARCH, "direct")["schemeCode"] == 3


def test_pick_regular_growth():
    assert pick_scheme(SEARCH, "regular")["schemeCode"] == 1


def test_pick_fails_cleanly():
    with pytest.raises(LookupError):
        pick_scheme([{"schemeCode": 9, "schemeName": "Some Fund Direct IDCW"}], "direct")


def test_parse_mfapi_nav_sorts_oldest_first():
    payload = {
        "meta": {"scheme_name": "x"},
        "data": [
            {"date": "27-11-2026", "nav": "56.41900"},
            {"date": "31-10-2026", "nav": "53.22800"},
        ],
    }
    s = parse_mfapi_nav(payload)
    assert list(s.index) == [pd.Timestamp("2026-10-31"), pd.Timestamp("2026-11-27")]
    assert s.iloc[-1] == pytest.approx(56.419)


def test_parse_empty_payload():
    with pytest.raises(ValueError):
        parse_mfapi_nav({"data": []})
