from __future__ import annotations

import logging
from datetime import date

import pandas as pd

from stock_sync.exceptions import DataQualityError, SchemaMismatch, WaitingDataError
from stock_sync.sync.dates import from_api_date
from stock_sync.sync.datasets import MARKET_DATASETS, PERIODIC_DATASETS
from stock_sync.tushare.fields import DATE_COLUMNS, EXPECTED_COLUMNS

logger = logging.getLogger(__name__)

_NON_MARKET_UNIQUE_KEYS: dict[str, tuple[str, ...]] = {
    "stock_basic": ("ts_code",),
    "trade_cal": ("exchange", "cal_date"),
    "index_basic": ("ts_code",),
    "ths_index": ("ts_code",),
}

NONNEGATIVE_COLUMNS: dict[str, tuple[str, ...]] = {
    dataset.name: dataset.nonnegative_columns
    for dataset in MARKET_DATASETS.values()
    if dataset.nonnegative_columns
}

UNIQUE_KEYS: dict[str, tuple[str, ...]] = {
    **_NON_MARKET_UNIQUE_KEYS,
    **{dataset.name: dataset.unique_keys for dataset in MARKET_DATASETS.values()},
    **{dataset.name: dataset.unique_keys for dataset in PERIODIC_DATASETS.values()},
}


def normalize_frame(table_name: str, df: pd.DataFrame) -> pd.DataFrame:
    df = validate_columns(table_name, df)
    df = convert_date_columns(table_name, df)
    df = drop_null_key_rows(table_name, df)
    df = drop_exact_duplicate_rows(table_name, df)
    validate_quality(table_name, df)
    return df


def validate_columns(table_name: str, df: pd.DataFrame) -> pd.DataFrame:
    expected = EXPECTED_COLUMNS[table_name]
    missing = [column for column in expected if column not in df.columns]
    if missing:
        raise SchemaMismatch(f"{table_name} missing columns: {', '.join(missing)}")

    extra = [column for column in df.columns if column not in expected]
    if extra:
        logger.warning(
            "tushare_extra_columns_ignored",
            extra={"event": "tushare_extra_columns_ignored", "table_name": table_name, "columns": extra},
        )

    return df.loc[:, list(expected)].copy()


def convert_date_columns(table_name: str, df: pd.DataFrame) -> pd.DataFrame:
    for column in DATE_COLUMNS.get(table_name, ()):
        if column in df.columns:
            df[column] = df[column].map(from_api_date)
    return df


def ensure_not_empty_for_trading_day(table_name: str, df: pd.DataFrame, trade_date: date) -> None:
    if df.empty:
        raise WaitingDataError(f"{table_name} has no data for trading day {trade_date.isoformat()}")


def drop_null_key_rows(table_name: str, df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or table_name not in MARKET_DATASETS:
        return df
    dataset = MARKET_DATASETS[table_name]
    if not dataset.drop_null_key_rows:
        return df

    key_columns = list(dataset.unique_keys)
    null_key_mask = df[key_columns].isna().any(axis=1)
    if not null_key_mask.any():
        return df

    dropped = int(null_key_mask.sum())
    logger.warning(
        "tushare_null_key_rows_dropped",
        extra={
            "event": "tushare_null_key_rows_dropped",
            "table_name": table_name,
            "row_count": dropped,
            "key_columns": key_columns,
        },
    )
    return df.loc[~null_key_mask].copy()


def drop_exact_duplicate_rows(table_name: str, df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or table_name not in MARKET_DATASETS:
        return df
    dataset = MARKET_DATASETS[table_name]
    if not dataset.drop_exact_duplicate_rows:
        return df

    duplicate_mask = df.duplicated(keep="first")
    if not duplicate_mask.any():
        return df

    dropped = int(duplicate_mask.sum())
    logger.warning(
        "tushare_exact_duplicate_rows_dropped",
        extra={
            "event": "tushare_exact_duplicate_rows_dropped",
            "table_name": table_name,
            "row_count": dropped,
        },
    )
    return df.loc[~duplicate_mask].copy()


def validate_quality(table_name: str, df: pd.DataFrame, expected_trade_date: date | None = None) -> None:
    if df.empty:
        return

    for column in UNIQUE_KEYS.get(table_name, ()):
        if df[column].isna().any():
            raise DataQualityError(f"{table_name}.{column} contains null values")

    unique_key = UNIQUE_KEYS.get(table_name)
    skip_duplicate_check = False
    if table_name in MARKET_DATASETS:
        skip_duplicate_check = MARKET_DATASETS[table_name].skip_duplicate_check
    elif table_name in PERIODIC_DATASETS:
        skip_duplicate_check = PERIODIC_DATASETS[table_name].skip_duplicate_check
    if unique_key and not skip_duplicate_check and df.duplicated(list(unique_key)).any():
        raise DataQualityError(f"{table_name} contains duplicate key rows: {', '.join(unique_key)}")

    if expected_trade_date is not None and "trade_date" in df.columns:
        actual_dates = set(df["trade_date"].dropna())
        if actual_dates != {expected_trade_date}:
            raise DataQualityError(
                f"{table_name}.trade_date mismatch: expected {expected_trade_date.isoformat()}, got {actual_dates}"
            )

    for column in NONNEGATIVE_COLUMNS.get(table_name, ()):
        if column in df.columns and (pd.to_numeric(df[column], errors="coerce") < 0).any():
            raise DataQualityError(f"{table_name}.{column} contains negative values")
