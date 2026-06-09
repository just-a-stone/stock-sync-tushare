from __future__ import annotations

import logging
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlparse, urlunparse

import pandas as pd
import requests
from tenacity import RetryCallState
from tenacity import retry, retry_if_exception_type, stop_after_attempt

from stock_sync.config import Settings, get_settings
from stock_sync.exceptions import ConfigurationError, TushareApiError, TushareRateLimitError
from stock_sync.sync.datasets import MARKET_DATASETS, PERIODIC_DATASETS, MarketDataset, PeriodicDataset
from stock_sync.tushare.fields import EXPECTED_COLUMNS

logger = logging.getLogger(__name__)

LIMIT_LIST_THS_TYPES: tuple[str, ...] = ("涨停池", "连扳池", "冲刺涨停", "炸板池", "跌停池")


class TushareClient:
    """Small client for the configured Tushare HTTP forwarding endpoint."""

    def __init__(self, settings: Settings | None = None, timeout: int = 30) -> None:
        self.settings = settings or get_settings()
        self.timeout = timeout

        if not self.settings.tushare_token:
            raise ConfigurationError("TUSHARE_TOKEN is required")
        if not self.settings.tushare_api_url:
            raise ConfigurationError("TUSHARE_API_URL is required")
        self._request_locks: dict[str, threading.Lock] = {}
        self._request_locks_guard = threading.Lock()

    def query(
        self,
        api_name: str,
        params: Mapping[str, Any] | None = None,
        fields: Sequence[str] | None = None,
    ) -> pd.DataFrame:
        payload: dict[str, Any] = {
            "api_name": api_name,
            "token": self.settings.tushare_token,
            "params": dict(params or {}),
        }
        if fields:
            payload["fields"] = ",".join(fields)

        result = self._post(payload)
        data = result.get("data") or {}
        columns = data.get("fields") or []
        items = data.get("items") or []
        return pd.DataFrame(items, columns=columns)

    def fetch_stock_basic(self, list_status: str) -> pd.DataFrame:
        fields = tuple(col for col in EXPECTED_COLUMNS["stock_basic"] if col != "list_status")
        df = self.query(
            "stock_basic",
            params={"exchange": "", "list_status": list_status},
            fields=fields,
        )
        if not df.empty:
            df["list_status"] = list_status
        return df

    def fetch_trade_cal(self, start_date: str, end_date: str, exchange: str = "SSE") -> pd.DataFrame:
        return self.query(
            "trade_cal",
            params={"exchange": exchange, "start_date": start_date, "end_date": end_date},
            fields=EXPECTED_COLUMNS["trade_cal"],
        )

    def fetch_daily(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["daily"], trade_date)

    def fetch_adj_factor(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["adj_factor"], trade_date)

    def fetch_daily_basic(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["daily_basic"], trade_date)

    def fetch_stk_limit(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["stk_limit"], trade_date)

    def fetch_limit_list_d(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["limit_list_d"], trade_date)

    def fetch_limit_list_ths(self, trade_date: str) -> pd.DataFrame:
        frames = [
            self.query(
                "limit_list_ths",
                params={"trade_date": trade_date, "limit_type": limit_type},
            )
            for limit_type in LIMIT_LIST_THS_TYPES
        ]
        records = []
        for frame in frames:
            if not frame.empty:
                records.extend(frame.to_dict(orient="records"))
        if not records:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["limit_list_ths"])
        return pd.DataFrame.from_records(records, columns=EXPECTED_COLUMNS["limit_list_ths"])

    def fetch_limit_cpt_list(self, trade_date: str) -> pd.DataFrame:
        df = self.query(
            "limit_cpt_list",
            params={"trade_date": trade_date},
        )
        if df.empty:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["limit_cpt_list"])
        return df

    def fetch_suspend_d(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["suspend_d"], trade_date)

    def fetch_stock_st(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["stock_st"], trade_date)

    def fetch_margin_detail(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["margin_detail"], trade_date)

    def fetch_ths_daily(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["ths_daily"], trade_date)

    def fetch_dc_index(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["dc_index"], trade_date)

    def fetch_dc_daily(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["dc_daily"], trade_date)

    def fetch_ths_member(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        fields = tuple(column for column in EXPECTED_COLUMNS["ths_member"] if column != "trade_date")
        df = self.query(
            "ths_member",
            params={"ts_code": ts_code, "trade_date": trade_date},
            fields=fields,
        )
        if df.empty:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["ths_member"])
        df["trade_date"] = trade_date
        return df.loc[:, list(EXPECTED_COLUMNS["ths_member"])]

    def fetch_dc_member(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        return self.query(
            "dc_member",
            params={"ts_code": ts_code, "trade_date": trade_date},
            fields=EXPECTED_COLUMNS["dc_member"],
        )

    def fetch_moneyflow(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["moneyflow"], trade_date)

    def fetch_moneyflow_dc(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["moneyflow_dc"], trade_date)

    def fetch_moneyflow_ths(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["moneyflow_ths"], trade_date)

    def fetch_moneyflow_cnt_ths(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["moneyflow_cnt_ths"], trade_date)

    def fetch_moneyflow_ind_ths(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["moneyflow_ind_ths"], trade_date)

    def fetch_top_list(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["top_list"], trade_date)

    def fetch_top_inst(self, trade_date: str) -> pd.DataFrame:
        return self.fetch_market(MARKET_DATASETS["top_inst"], trade_date)

    def fetch_fina_indicator(self, period: str) -> pd.DataFrame:
        return self.fetch_periodic(PERIODIC_DATASETS["fina_indicator"], period)

    def fetch_forecast(self, period: str) -> pd.DataFrame:
        return self.fetch_periodic(PERIODIC_DATASETS["forecast"], period)

    def fetch_express(self, period: str) -> pd.DataFrame:
        return self.fetch_periodic(PERIODIC_DATASETS["express"], period)

    def fetch_index_basic(self, market: str) -> pd.DataFrame:
        return self.query(
            "index_basic",
            params={"market": market},
            fields=EXPECTED_COLUMNS["index_basic"],
        )

    def fetch_ths_index(self) -> pd.DataFrame:
        return self.query(
            "ths_index",
            params={},
            fields=EXPECTED_COLUMNS["ths_index"],
        )

    def fetch_index_daily(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        return self.query(
            "index_daily",
            params={"ts_code": ts_code, "trade_date": trade_date},
            fields=EXPECTED_COLUMNS["index_daily"],
        )

    def fetch_index_daily_range(self, ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        return self.query(
            "index_daily",
            params={"ts_code": ts_code, "start_date": start_date, "end_date": end_date},
            fields=EXPECTED_COLUMNS["index_daily"],
        )

    def fetch_market(self, dataset: MarketDataset, trade_date: str) -> pd.DataFrame:
        if dataset.name == "limit_list_ths":
            return self.fetch_limit_list_ths(trade_date)
        if dataset.name == "limit_cpt_list":
            return self.fetch_limit_cpt_list(trade_date)
        return self.query(
            dataset.api_name,
            params={"trade_date": trade_date},
            fields=dataset.expected_columns,
        )

    def fetch_periodic(self, dataset: PeriodicDataset, period: str) -> pd.DataFrame:
        return self.query(
            dataset.api_name,
            params={dataset.api_param: period},
            fields=dataset.expected_columns,
        )

    def _post(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self._post_with_retry(payload)

    def _url_for_api(self, api_name: str) -> str:
        parsed = urlparse(self.settings.tushare_api_url)
        path = parsed.path.rstrip("/")
        if path:
            return self.settings.tushare_api_url
        return urlunparse(parsed._replace(path=f"/{api_name}"))

    def _post_with_retry(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        api_name = str(payload.get("api_name", ""))

        def wait_for_retry(retry_state: RetryCallState) -> float:
            exc = retry_state.outcome.exception() if retry_state.outcome else None
            if isinstance(exc, TushareRateLimitError):
                return self.settings.rate_limit_retry_wait_seconds
            return self.settings.retry_wait_seconds

        def log_before_sleep(retry_state: RetryCallState) -> None:
            exc = retry_state.outcome.exception() if retry_state.outcome else None
            sleep_seconds = retry_state.next_action.sleep if retry_state.next_action else None
            logger.warning(
                "tushare_request_retry",
                extra={
                    "event": "tushare_request_retry",
                    "api_name": api_name,
                    "attempt_number": retry_state.attempt_number,
                    "sleep_seconds": sleep_seconds,
                    "error_type": type(exc).__name__ if exc else None,
                    "error_message": str(exc) if exc else None,
                },
            )

        @retry(
            stop=stop_after_attempt(self.settings.max_retries),
            wait=wait_for_retry,
            retry=retry_if_exception_type((requests.RequestException, TushareApiError)),
            before_sleep=log_before_sleep,
            reraise=True,
        )
        def do_post() -> dict[str, Any]:
            logger.info("tushare_request_start", extra={"event": "tushare_request_start", "api_name": api_name})
            try:
                response = requests.post(
                    self._url_for_api(api_name),
                    json=dict(payload),
                    timeout=self.timeout,
                )
                response.raise_for_status()
                result = response.json()
                if result.get("code") != 0:
                    message = f"{api_name} failed: {result.get('msg')}"
                    if _is_rate_limit_message(message):
                        raise TushareRateLimitError(message)
                    raise TushareApiError(message)
                logger.info(
                    "tushare_request_success",
                    extra={
                        "event": "tushare_request_success",
                        "api_name": api_name,
                        "row_count": len((result.get("data") or {}).get("items") or []),
                    },
                )
                return result
            finally:
                if self.settings.request_sleep_seconds > 0:
                    time.sleep(self.settings.request_sleep_seconds)

        with self._lock_for_api(api_name):
            return do_post()

    def _lock_for_api(self, api_name: str) -> threading.Lock:
        with self._request_locks_guard:
            lock = self._request_locks.get(api_name)
            if lock is None:
                lock = threading.Lock()
                self._request_locks[api_name] = lock
            return lock


def _is_rate_limit_message(message: str) -> bool:
    lowered = message.lower()
    return "rate limit" in lowered or "reduce the concurrency" in lowered
