from __future__ import annotations

from datetime import date
from math import nan

from stock_sync.sync.dates import from_api_date


def test_from_api_date_treats_empty_values_as_none() -> None:
    assert from_api_date(None) is None
    assert from_api_date("") is None
    assert from_api_date(nan) is None
    assert from_api_date("nan") is None


def test_from_api_date_parses_tushare_date_string() -> None:
    assert from_api_date("20240102") == date(2024, 1, 2)
