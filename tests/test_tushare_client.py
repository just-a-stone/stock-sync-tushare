from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from stock_sync.config import Settings
from stock_sync.exceptions import TushareRateLimitError
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.sync.validation import normalize_frame, validate_quality
from stock_sync.tushare import TushareClient
from stock_sync.tushare.fields import EXPECTED_COLUMNS

from .conftest import INTEGRATION_TRADE_DATE

MONEYFLOW_TRADE_DATE = date(2025, 1, 2)
SECTOR_TRADE_DATE = date(2026, 5, 20)
LIMIT_TRADE_DATE = date(2025, 5, 30)


def _settings_with_api_url(api_url: str) -> Settings:
    return Settings(
        tushare_token="token",
        tushare_api_url=api_url,
        database_url="postgresql+psycopg://user:pass@localhost/test",
        default_start_date=date(2000, 1, 1),
        trade_cal_start_date=date(1990, 1, 1),
        trade_cal_end_date=date(2035, 12, 31),
        request_sleep_seconds=0,
        max_retries=1,
        retry_wait_seconds=0,
        rate_limit_retry_wait_seconds=0,
        log_dir=Path("logs"),
        log_retention_days=1,
        log_level="INFO",
        index_daily_codes=("000001.SH",),
    )


def test_tushare_client_uses_path_style_url_for_root_endpoint() -> None:
    client = TushareClient(settings=_settings_with_api_url("https://example.com/tushare"))

    assert client._url_for_api("stock_basic") == "https://example.com/tushare/stock_basic"


def test_tushare_client_keeps_legacy_proxy_url_with_path() -> None:
    url = "https://example.com/api/tushare"
    client = TushareClient(settings=_settings_with_api_url(url))

    assert client._url_for_api("stock_basic") == url


def test_tushare_client_retries_rate_limit_with_dedicated_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings_with_api_url("https://example.com/tushare")
    settings = replace(settings, max_retries=2, rate_limit_retry_wait_seconds=7)
    client = TushareClient(settings=settings)
    responses = [
        {"code": -1, "msg": "rate limited (Please reduce the concurrency.)"},
        {"code": 0, "data": {"fields": ["ts_code"], "items": [["000001.SZ"]]}},
    ]
    sleeps: list[float] = []

    def fake_post(*args: object, **kwargs: object) -> SimpleNamespace:
        result = responses.pop(0)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: result)

    monkeypatch.setattr("stock_sync.tushare.client.requests.post", fake_post)
    monkeypatch.setattr("stock_sync.tushare.client.time.sleep", sleeps.append)

    df = client.query("daily")

    assert df.to_dict(orient="records") == [{"ts_code": "000001.SZ"}]
    assert sleeps == [7]


def test_tushare_client_surfaces_rate_limit_after_retry_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings_with_api_url("https://example.com/tushare")
    settings = replace(settings, max_retries=1, rate_limit_retry_wait_seconds=0)
    client = TushareClient(settings=settings)

    def fake_post(*args: object, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"code": -1, "msg": "Please reduce the concurrency."},
        )

    monkeypatch.setattr("stock_sync.tushare.client.requests.post", fake_post)

    with pytest.raises(TushareRateLimitError):
        client.query("daily")


def test_tushare_client_serializes_same_api_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TushareClient(settings=_settings_with_api_url("https://example.com/tushare"))
    guard = threading.Lock()
    active_by_api: dict[str, int] = {}
    max_active_by_api: dict[str, int] = {}

    def fake_post(*args: object, **kwargs: object) -> SimpleNamespace:
        api_name = kwargs["json"]["api_name"]
        with guard:
            active_by_api[api_name] = active_by_api.get(api_name, 0) + 1
            max_active_by_api[api_name] = max(max_active_by_api.get(api_name, 0), active_by_api[api_name])
        time.sleep(0.01)
        with guard:
            active_by_api[api_name] -= 1
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"code": 0, "data": {"fields": ["ts_code"], "items": [["000001.SZ"]]}},
        )

    monkeypatch.setattr("stock_sync.tushare.client.requests.post", fake_post)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(client.query, "daily") for _ in range(2)]
        for future in futures:
            future.result(timeout=2)

    assert max_active_by_api == {"daily": 1}


def test_tushare_client_allows_different_api_requests_to_overlap(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TushareClient(settings=_settings_with_api_url("https://example.com/tushare"))
    barrier = threading.Barrier(2)
    entered: list[str] = []
    guard = threading.Lock()

    def fake_post(*args: object, **kwargs: object) -> SimpleNamespace:
        api_name = kwargs["json"]["api_name"]
        with guard:
            entered.append(api_name)
        barrier.wait(timeout=2)
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"code": 0, "data": {"fields": ["ts_code"], "items": [["000001.SZ"]]}},
        )

    monkeypatch.setattr("stock_sync.tushare.client.requests.post", fake_post)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(client.query, api_name) for api_name in ("daily", "adj_factor")]
        for future in futures:
            future.result(timeout=3)

    assert set(entered) == {"daily", "adj_factor"}


def test_tushare_limit_cpt_list_fetch_market_omits_fields_for_empty_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TushareClient(settings=_settings_with_api_url("https://example.com/tushare"))
    payloads: list[dict[str, object]] = []

    def fake_post(*args: object, **kwargs: object) -> SimpleNamespace:
        payloads.append(kwargs["json"])
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"code": 0, "data": {"fields": [], "items": []}},
        )

    monkeypatch.setattr("stock_sync.tushare.client.requests.post", fake_post)

    df = client.fetch_market(MARKET_DATASETS["limit_cpt_list"], "20260601")

    assert payloads == [
        {
            "api_name": "limit_cpt_list",
            "token": "token",
            "params": {"trade_date": "20260601"},
        }
    ]
    assert df.empty
    assert tuple(df.columns) == EXPECTED_COLUMNS["limit_cpt_list"]


def test_tushare_daily_live_contract(client: TushareClient) -> None:
    df = client.fetch_daily(INTEGRATION_TRADE_DATE.strftime("%Y%m%d"))

    normalized = normalize_frame("daily", df)
    validate_quality("daily", normalized, expected_trade_date=INTEGRATION_TRADE_DATE)

    assert not normalized.empty
    assert set(normalized["trade_date"]) == {INTEGRATION_TRADE_DATE}
    assert normalized["ts_code"].notna().all()


def test_tushare_stock_basic_live_contract(client: TushareClient) -> None:
    df = client.fetch_stock_basic("L")

    normalized = normalize_frame("stock_basic", df)

    assert not normalized.empty
    assert set(normalized["list_status"]) == {"L"}
    assert normalized["ts_code"].is_unique
    assert normalized["list_date"].notna().any()
    assert normalized["fullname"].notna().any()
    assert normalized["enname"].notna().any()
    assert normalized["exchange"].notna().any()
    assert normalized["curr_type"].notna().any()
    assert normalized["is_hs"].notna().any()


@pytest.mark.parametrize(
    ("table_name", "fetcher_name", "trade_date"),
    (
        ("stk_limit", "fetch_stk_limit", INTEGRATION_TRADE_DATE),
        ("limit_list_d", "fetch_limit_list_d", LIMIT_TRADE_DATE),
        ("limit_list_ths", "fetch_limit_list_ths", LIMIT_TRADE_DATE),
        ("limit_cpt_list", "fetch_limit_cpt_list", LIMIT_TRADE_DATE),
        ("suspend_d", "fetch_suspend_d", INTEGRATION_TRADE_DATE),
        ("stock_st", "fetch_stock_st", MONEYFLOW_TRADE_DATE),
        ("margin_detail", "fetch_margin_detail", INTEGRATION_TRADE_DATE),
        ("ths_daily", "fetch_ths_daily", SECTOR_TRADE_DATE),
        ("dc_index", "fetch_dc_index", SECTOR_TRADE_DATE),
        ("dc_daily", "fetch_dc_daily", INTEGRATION_TRADE_DATE),
        ("moneyflow", "fetch_moneyflow", INTEGRATION_TRADE_DATE),
        ("moneyflow_dc", "fetch_moneyflow_dc", INTEGRATION_TRADE_DATE),
        ("moneyflow_ths", "fetch_moneyflow_ths", MONEYFLOW_TRADE_DATE),
        ("moneyflow_cnt_ths", "fetch_moneyflow_cnt_ths", MONEYFLOW_TRADE_DATE),
        ("moneyflow_ind_ths", "fetch_moneyflow_ind_ths", MONEYFLOW_TRADE_DATE),
    ),
)
def test_tushare_market_live_contract(
    table_name: str,
    fetcher_name: str,
    trade_date: date,
    client: TushareClient,
) -> None:
    df = getattr(client, fetcher_name)(trade_date.strftime("%Y%m%d"))

    normalized = normalize_frame(table_name, df)
    validate_quality(table_name, normalized, expected_trade_date=trade_date)

    assert not normalized.empty
    assert set(normalized["trade_date"]) == {trade_date}
    assert normalized["ts_code"].notna().all()


def test_tushare_limit_list_ths_live_contract_fetches_all_types(client: TushareClient) -> None:
    df = client.fetch_limit_list_ths(LIMIT_TRADE_DATE.strftime("%Y%m%d"))

    normalized = normalize_frame("limit_list_ths", df)
    validate_quality("limit_list_ths", normalized, expected_trade_date=LIMIT_TRADE_DATE)

    assert {"涨停池", "连扳池", "冲刺涨停", "炸板池", "跌停池"} <= set(normalized["limit_type"])


def test_tushare_index_basic_live_contract(client: TushareClient) -> None:
    df = client.fetch_index_basic(market="SSE")

    normalized = normalize_frame("index_basic", df)

    assert not normalized.empty
    assert normalized["ts_code"].is_unique
    assert normalized["ts_code"].notna().all()


def test_tushare_ths_index_live_contract(client: TushareClient) -> None:
    df = client.fetch_ths_index()

    normalized = normalize_frame("ths_index", df)

    assert not normalized.empty
    assert normalized["ts_code"].is_unique
    assert normalized["ts_code"].notna().all()


def test_tushare_index_daily_live_contract(client: TushareClient) -> None:
    df = client.fetch_index_daily(ts_code="000001.SH", trade_date=INTEGRATION_TRADE_DATE.strftime("%Y%m%d"))

    normalized = normalize_frame("index_daily", df)
    validate_quality("index_daily", normalized, expected_trade_date=INTEGRATION_TRADE_DATE)

    assert not normalized.empty
    assert set(normalized["trade_date"]) == {INTEGRATION_TRADE_DATE}
    assert set(normalized["ts_code"]) == {"000001.SH"}


@pytest.mark.parametrize(
    ("table_name", "fetcher_name", "ts_code"),
    (
        ("ths_member", "fetch_ths_member", "885564.TI"),
        ("dc_member", "fetch_dc_member", "BK0481.DC"),
    ),
)
def test_tushare_sector_member_live_contract(
    table_name: str,
    fetcher_name: str,
    ts_code: str,
    client: TushareClient,
) -> None:
    df = getattr(client, fetcher_name)(ts_code=ts_code, trade_date=SECTOR_TRADE_DATE.strftime("%Y%m%d"))

    normalized = normalize_frame(table_name, df)
    validate_quality(table_name, normalized, expected_trade_date=SECTOR_TRADE_DATE)

    assert not normalized.empty
    assert set(normalized["trade_date"]) == {SECTOR_TRADE_DATE}
    assert set(normalized["ts_code"]) == {ts_code}
