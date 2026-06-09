from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from stock_sync.exceptions import DataQualityError
from stock_sync.sync.validation import normalize_frame
from stock_sync.tushare.fields import EXPECTED_COLUMNS


def test_stock_basic_normalize_keeps_full_fields_and_converts_dates() -> None:
    row = {
        "ts_code": "000001.SZ",
        "symbol": "000001",
        "name": "Ping An Bank",
        "area": "Shenzhen",
        "industry": "Bank",
        "fullname": "Ping An Bank Co., Ltd.",
        "enname": "Ping An Bank Co., Ltd.",
        "cnspell": "payh",
        "market": "Main Board",
        "exchange": "SZSE",
        "curr_type": "CNY",
        "list_status": "L",
        "list_date": "19910403",
        "delist_date": "",
        "is_hs": "S",
        "act_name": "Shenzhen Investment Holdings",
        "act_ent_type": "Local SOE",
        "ignored": "extra",
    }

    normalized = normalize_frame("stock_basic", pd.DataFrame([row]))

    assert tuple(normalized.columns) == EXPECTED_COLUMNS["stock_basic"]
    assert normalized.loc[0, "list_date"] == date(1991, 4, 3)
    assert normalized.loc[0, "delist_date"] is None
    assert normalized.loc[0, "fullname"] == "Ping An Bank Co., Ltd."
    assert normalized.loc[0, "exchange"] == "SZSE"


def test_moneyflow_cnt_ths_normalize_drops_null_ts_code_rows() -> None:
    rows = [
        {
            "trade_date": "20260520",
            "ts_code": "885001.TI",
            "name": "Valid Concept",
            "lead_stock": "Valid Lead",
            "close_price": 10.5,
            "pct_change": 1.2,
            "industry_index": 1234.5,
            "company_num": 10,
            "pct_change_stock": 1.0,
            "net_buy_amount": 100,
            "net_sell_amount": 50,
            "net_amount": 50,
        },
        {
            "trade_date": "20260520",
            "ts_code": None,
            "name": "AI视频",
            "lead_stock": "博纳影业",
            "close_price": 9.71,
            "pct_change": -2.94,
            "industry_index": 2439.08,
            "company_num": 48,
            "pct_change_stock": 2.86,
            "net_buy_amount": 83,
            "net_sell_amount": 119,
            "net_amount": -36,
        },
    ]

    normalized = normalize_frame("moneyflow_cnt_ths", pd.DataFrame(rows))

    assert len(normalized) == 1
    assert normalized.loc[0, "ts_code"] == "885001.TI"
    assert normalized.loc[0, "trade_date"] == date(2026, 5, 20)


def test_daily_normalize_rejects_null_ts_code_rows() -> None:
    row = {
        "ts_code": None,
        "trade_date": "20260520",
        "open": 10,
        "high": 11,
        "low": 9,
        "close": 10.5,
        "pre_close": 10,
        "change": 0.5,
        "pct_chg": 5,
        "vol": 1000,
        "amount": 10000,
    }

    with pytest.raises(DataQualityError, match="daily.ts_code contains null values"):
        normalize_frame("daily", pd.DataFrame([row]))


def test_limit_list_d_normalize_drops_exact_duplicate_rows() -> None:
    rows = [
        {
            "trade_date": "20260526",
            "ts_code": "000506.SZ",
            "industry": "Gold",
            "name": "Zhaojin Gold",
            "close": 15.40,
            "pct_chg": 10.0,
            "amount": 100000,
            "limit_amount": 5000,
            "float_mv": 1000000,
            "total_mv": 1200000,
            "turnover_ratio": 1.5,
            "fd_amount": 3000,
            "first_time": "102518",
            "last_time": "102518",
            "open_times": 0,
            "up_stat": "1/1",
            "limit_times": 1,
            "limit": "U",
        },
        {
            "trade_date": "20260526",
            "ts_code": "000506.SZ",
            "industry": "Gold",
            "name": "Zhaojin Gold",
            "close": 15.40,
            "pct_chg": 10.0,
            "amount": 100000,
            "limit_amount": 5000,
            "float_mv": 1000000,
            "total_mv": 1200000,
            "turnover_ratio": 1.5,
            "fd_amount": 3000,
            "first_time": "102518",
            "last_time": "102518",
            "open_times": 0,
            "up_stat": "1/1",
            "limit_times": 1,
            "limit": "U",
        },
    ]

    normalized = normalize_frame("limit_list_d", pd.DataFrame(rows))

    assert len(normalized) == 1
    assert normalized.loc[0, "trade_date"] == date(2026, 5, 26)


def test_limit_list_d_rejects_same_key_with_different_values() -> None:
    rows = [
        {
            "trade_date": "20260526",
            "ts_code": "000506.SZ",
            "industry": "Gold",
            "name": "Zhaojin Gold",
            "close": 15.40,
            "pct_chg": 10.0,
            "amount": 100000,
            "limit_amount": 5000,
            "float_mv": 1000000,
            "total_mv": 1200000,
            "turnover_ratio": 1.5,
            "fd_amount": 3000,
            "first_time": "102518",
            "last_time": "102518",
            "open_times": 0,
            "up_stat": "1/1",
            "limit_times": 1,
            "limit": "U",
        },
        {
            "trade_date": "20260526",
            "ts_code": "000506.SZ",
            "industry": "Gold",
            "name": "Zhaojin Gold",
            "close": 15.41,
            "pct_chg": 10.0,
            "amount": 100000,
            "limit_amount": 5000,
            "float_mv": 1000000,
            "total_mv": 1200000,
            "turnover_ratio": 1.5,
            "fd_amount": 3000,
            "first_time": "102518",
            "last_time": "102518",
            "open_times": 0,
            "up_stat": "1/1",
            "limit_times": 1,
            "limit": "U",
        },
    ]

    with pytest.raises(DataQualityError, match="limit_list_d contains duplicate key rows"):
        normalize_frame("limit_list_d", pd.DataFrame(rows))


def test_limit_cpt_list_normalize_drops_exact_duplicate_rows() -> None:
    rows = [
        {
            "ts_code": "885699.TI",
            "name": "ST Board",
            "trade_date": "20260526",
            "days": 1,
            "up_stat": "12 days 10 boards",
            "cons_nums": 12,
            "up_nums": 18,
            "pct_chg": -0.9271,
            "rank": 1,
        },
        {
            "ts_code": "885699.TI",
            "name": "ST Board",
            "trade_date": "20260526",
            "days": 1,
            "up_stat": "12 days 10 boards",
            "cons_nums": 12,
            "up_nums": 18,
            "pct_chg": -0.9271,
            "rank": 1,
        },
        {
            "ts_code": "885431.TI",
            "name": "New Energy Vehicles",
            "trade_date": "20260526",
            "days": 20,
            "up_stat": "12 days 10 boards",
            "cons_nums": 7,
            "up_nums": 14,
            "pct_chg": -1.2867,
            "rank": 2,
        },
    ]

    normalized = normalize_frame("limit_cpt_list", pd.DataFrame(rows))

    assert len(normalized) == 2
    assert normalized["ts_code"].tolist() == ["885699.TI", "885431.TI"]
    assert set(normalized["trade_date"]) == {date(2026, 5, 26)}


def test_limit_cpt_list_rejects_same_key_with_different_values() -> None:
    rows = [
        {
            "ts_code": "885699.TI",
            "name": "ST Board",
            "trade_date": "20260526",
            "days": 1,
            "up_stat": "12 days 10 boards",
            "cons_nums": 12,
            "up_nums": 18,
            "pct_chg": -0.9271,
            "rank": 1,
        },
        {
            "ts_code": "885699.TI",
            "name": "ST Board",
            "trade_date": "20260526",
            "days": 1,
            "up_stat": "12 days 10 boards",
            "cons_nums": 12,
            "up_nums": 18,
            "pct_chg": -0.9271,
            "rank": 2,
        },
    ]

    with pytest.raises(DataQualityError, match="limit_cpt_list contains duplicate key rows"):
        normalize_frame("limit_cpt_list", pd.DataFrame(rows))


def test_suspend_d_allows_same_stock_day_with_different_suspend_type() -> None:
    rows = [
        {
            "ts_code": "600572.SH",
            "trade_date": "20110523",
            "suspend_timing": None,
            "suspend_type": "R",
        },
        {
            "ts_code": "600572.SH",
            "trade_date": "20110523",
            "suspend_timing": None,
            "suspend_type": "S",
        },
    ]

    normalized = normalize_frame("suspend_d", pd.DataFrame(rows))

    assert len(normalized) == 2
    assert set(normalized["suspend_type"]) == {"R", "S"}
    assert set(normalized["trade_date"]) == {date(2011, 5, 23)}


def test_suspend_d_rejects_duplicate_suspend_type_for_same_stock_day() -> None:
    rows = [
        {
            "ts_code": "600572.SH",
            "trade_date": "20110523",
            "suspend_timing": None,
            "suspend_type": "R",
        },
        {
            "ts_code": "600572.SH",
            "trade_date": "20110523",
            "suspend_timing": None,
            "suspend_type": "R",
        },
    ]

    with pytest.raises(DataQualityError, match="suspend_d contains duplicate key rows"):
        normalize_frame("suspend_d", pd.DataFrame(rows))
