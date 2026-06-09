from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date
from datetime import timedelta

import pandas as pd

from stock_sync.db.runs import finish_sync_run, start_sync_run
from stock_sync.db.writer import truncate_and_insert
from stock_sync.exceptions import DataQualityError
from stock_sync.sync.context import SyncContext
from stock_sync.sync.dates import to_api_date
from stock_sync.sync.timing import elapsed_ms, elapsed_seconds
from stock_sync.sync.validation import normalize_frame
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RefreshResult:
    table_name: str
    row_count: int
    run_id: int


def refresh_trade_cal(ctx: SyncContext | None = None) -> RefreshResult:
    ctx = ctx or SyncContext.default()
    settings = ctx.settings
    engine = ctx.engine
    client = ctx.client
    run_id = start_sync_run("refresh-trade-cal", mode="refresh", engine=engine)
    started = time.perf_counter()

    try:
        logger.info("refresh_trade_cal_start", extra={"event": "refresh_trade_cal_start", "run_id": run_id})
        api_started = time.perf_counter()
        frames = [
            client.fetch_trade_cal(start_date=to_api_date(start_date), end_date=to_api_date(end_date))
            for start_date, end_date in _date_chunks(settings.trade_cal_start_date, settings.trade_cal_end_date)
        ]
        api_latency_ms = elapsed_ms(api_started)
        df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        df = normalize_frame("trade_cal", df)
        if df.empty:
            raise DataQualityError("trade_cal refresh returned no rows")

        db_started = time.perf_counter()
        with engine.begin() as conn:
            row_count = truncate_and_insert(conn, "trade_cal", df)
        db_write_latency_ms = elapsed_ms(db_started)

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "refresh_trade_cal_success",
            extra={
                "event": "refresh_trade_cal_success",
                "run_id": run_id,
                "row_count": row_count,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return RefreshResult(table_name="trade_cal", row_count=row_count, run_id=run_id)
    except Exception as exc:
        finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        logger.exception(
            "refresh_trade_cal_failed",
            extra={"event": "refresh_trade_cal_failed", "run_id": run_id, "error_message": str(exc)},
        )
        raise


def _date_chunks(start_date: date, end_date: date, years_per_chunk: int = 5) -> list[tuple[date, date]]:
    chunks: list[tuple[date, date]] = []
    current = start_date
    while current <= end_date:
        chunk_end_year = current.year + years_per_chunk - 1
        chunk_end = min(date(chunk_end_year, 12, 31), end_date)
        chunks.append((current, chunk_end))
        current = chunk_end + timedelta(days=1)
    return chunks


def refresh_stock_basic(ctx: SyncContext | None = None) -> RefreshResult:
    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    client = ctx.client
    run_id = start_sync_run("refresh-stock-basic", mode="refresh", engine=engine)
    started = time.perf_counter()

    try:
        logger.info("refresh_stock_basic_start", extra={"event": "refresh_stock_basic_start", "run_id": run_id})
        api_started = time.perf_counter()
        frames: list[pd.DataFrame] = []
        for list_status in ("L", "D", "P"):
            raw = client.fetch_stock_basic(list_status=list_status)
            if raw.empty:
                logger.warning(
                    "stock_basic_status_empty",
                    extra={
                        "event": "stock_basic_status_empty",
                        "run_id": run_id,
                        "list_status": list_status,
                    },
                )
                continue
            frames.append(normalize_frame("stock_basic", raw))
        api_latency_ms = elapsed_ms(api_started)

        if not frames:
            raise DataQualityError("stock_basic refresh returned no rows")

        df = pd.concat(frames, ignore_index=True)
        if df["ts_code"].duplicated().any():
            duplicates = sorted(df.loc[df["ts_code"].duplicated(), "ts_code"].head(10).tolist())
            raise DataQualityError(f"stock_basic contains duplicate ts_code values: {duplicates}")

        db_started = time.perf_counter()
        with engine.begin() as conn:
            row_count = truncate_and_insert(conn, "stock_basic", df)
        db_write_latency_ms = elapsed_ms(db_started)

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "refresh_stock_basic_success",
            extra={
                "event": "refresh_stock_basic_success",
                "run_id": run_id,
                "row_count": row_count,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return RefreshResult(table_name="stock_basic", row_count=row_count, run_id=run_id)
    except Exception as exc:
        finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        logger.exception(
            "refresh_stock_basic_failed",
            extra={"event": "refresh_stock_basic_failed", "run_id": run_id, "error_message": str(exc)},
        )
        raise


INDEX_BASIC_MARKETS: tuple[str, ...] = ("MSCI", "CSI", "SSE", "SZSE", "CICC", "SW", "OTH")


def refresh_index_basic(ctx: SyncContext | None = None) -> RefreshResult:
    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    client = ctx.client
    run_id = start_sync_run("refresh-index-basic", mode="refresh", engine=engine)
    started = time.perf_counter()

    try:
        logger.info("refresh_index_basic_start", extra={"event": "refresh_index_basic_start", "run_id": run_id})
        api_started = time.perf_counter()
        frames: list[pd.DataFrame] = []
        for market in INDEX_BASIC_MARKETS:
            raw = client.fetch_index_basic(market=market)
            if raw.empty:
                logger.warning(
                    "index_basic_market_empty",
                    extra={
                        "event": "index_basic_market_empty",
                        "run_id": run_id,
                        "market": market,
                    },
                )
                continue
            frames.append(normalize_frame("index_basic", raw))
        api_latency_ms = elapsed_ms(api_started)

        if not frames:
            raise DataQualityError("index_basic refresh returned no rows")

        df = pd.concat(frames, ignore_index=True)
        if df["ts_code"].duplicated().any():
            duplicates = sorted(df.loc[df["ts_code"].duplicated(), "ts_code"].head(10).tolist())
            raise DataQualityError(f"index_basic contains duplicate ts_code values: {duplicates}")

        db_started = time.perf_counter()
        with engine.begin() as conn:
            row_count = truncate_and_insert(conn, "index_basic", df)
        db_write_latency_ms = elapsed_ms(db_started)

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "refresh_index_basic_success",
            extra={
                "event": "refresh_index_basic_success",
                "run_id": run_id,
                "row_count": row_count,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return RefreshResult(table_name="index_basic", row_count=row_count, run_id=run_id)
    except Exception as exc:
        finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        logger.exception(
            "refresh_index_basic_failed",
            extra={"event": "refresh_index_basic_failed", "run_id": run_id, "error_message": str(exc)},
        )
        raise


def refresh_ths_index(ctx: SyncContext | None = None) -> RefreshResult:
    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    client = ctx.client
    run_id = start_sync_run("refresh-ths-index", mode="refresh", engine=engine)
    started = time.perf_counter()

    try:
        logger.info("refresh_ths_index_start", extra={"event": "refresh_ths_index_start", "run_id": run_id})
        api_started = time.perf_counter()
        df = normalize_frame("ths_index", client.fetch_ths_index())
        api_latency_ms = elapsed_ms(api_started)

        if df.empty:
            raise DataQualityError("ths_index refresh returned no rows")
        if df["ts_code"].duplicated().any():
            duplicates = sorted(df.loc[df["ts_code"].duplicated(), "ts_code"].head(10).tolist())
            raise DataQualityError(f"ths_index contains duplicate ts_code values: {duplicates}")

        db_started = time.perf_counter()
        with engine.begin() as conn:
            row_count = truncate_and_insert(conn, "ths_index", df)
        db_write_latency_ms = elapsed_ms(db_started)

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "refresh_ths_index_success",
            extra={
                "event": "refresh_ths_index_success",
                "run_id": run_id,
                "row_count": row_count,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return RefreshResult(table_name="ths_index", row_count=row_count, run_id=run_id)
    except Exception as exc:
        finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        logger.exception(
            "refresh_ths_index_failed",
            extra={"event": "refresh_ths_index_failed", "run_id": run_id, "error_message": str(exc)},
        )
        raise
