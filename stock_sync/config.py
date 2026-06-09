from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE_ENV_VAR = "STOCK_SYNC_ENV_FILE"


def _parse_date(name: str, default: str) -> date:
    value = os.getenv(name, default)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO date, got {value!r}") from exc


def _parse_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a float, got {value!r}") from exc


def _parse_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc


def _parse_str_tuple(name: str, default: str) -> tuple[str, ...]:
    value = os.getenv(name, default)
    return tuple(item.strip() for item in value.split(",") if item.strip())


DEFAULT_INDEX_DAILY_CODES = "000001.SH,399001.SZ,399006.SZ,000300.SH,000905.SH,000852.SH,000688.SH"


@dataclass(frozen=True)
class Settings:
    tushare_token: str
    tushare_api_url: str
    database_url: str
    default_start_date: date
    trade_cal_start_date: date
    trade_cal_end_date: date
    request_sleep_seconds: float
    max_retries: int
    retry_wait_seconds: float
    rate_limit_retry_wait_seconds: float
    log_dir: Path
    log_retention_days: int
    log_level: str
    index_daily_codes: tuple[str, ...]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env_file = os.getenv(ENV_FILE_ENV_VAR)
    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv()

    return Settings(
        tushare_token=os.getenv("TUSHARE_TOKEN", ""),
        tushare_api_url=os.getenv(
            "TUSHARE_API_URL",
            "https://your-tushare-forwarder.example.com/api/tushare",
        ),
        database_url=os.getenv("DATABASE_URL", ""),
        default_start_date=_parse_date("STOCK_SYNC_DEFAULT_START_DATE", "2000-01-01"),
        trade_cal_start_date=_parse_date("STOCK_SYNC_TRADE_CAL_START_DATE", "1990-01-01"),
        trade_cal_end_date=_parse_date("STOCK_SYNC_TRADE_CAL_END_DATE", "2035-12-31"),
        request_sleep_seconds=_parse_float("STOCK_SYNC_REQUEST_SLEEP_SECONDS", 0.5),
        max_retries=_parse_int("STOCK_SYNC_MAX_RETRIES", 3),
        retry_wait_seconds=_parse_float("STOCK_SYNC_RETRY_WAIT_SECONDS", 1.0),
        rate_limit_retry_wait_seconds=_parse_float("STOCK_SYNC_RATE_LIMIT_RETRY_WAIT_SECONDS", 30.0),
        log_dir=Path(os.getenv("STOCK_SYNC_LOG_DIR", "./logs")),
        log_retention_days=_parse_int("STOCK_SYNC_LOG_RETENTION_DAYS", 30),
        log_level=os.getenv("STOCK_SYNC_LOG_LEVEL", "INFO").upper(),
        index_daily_codes=_parse_str_tuple("STOCK_SYNC_INDEX_DAILY_CODES", DEFAULT_INDEX_DAILY_CODES),
    )
