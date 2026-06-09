from __future__ import annotations

import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.db.runs import finish_sync_run, start_sync_run
from stock_sync.db.state import (
    get_task_status,
    is_open_trade_date,
    latest_open_trade_date,
    mark_task_finished,
    mark_task_running,
    open_trade_dates_between,
    reset_running_tasks,
    trade_cal_has_rows,
)
from stock_sync.db.timescale import decompress_chunks, ensure_rewrite_allowed
from stock_sync.db.writer import replace_trade_date
from stock_sync.exceptions import DataQualityError, StockSyncError, WaitingDataError
from stock_sync.sync.backfill import BackfillError, BackfillResult
from stock_sync.sync.context import SyncContext
from stock_sync.sync.dates import to_api_date
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.sync.market import MarketSyncResult
from stock_sync.sync.timing import elapsed_ms, elapsed_seconds
from stock_sync.sync.validation import ensure_not_empty_for_trading_day, normalize_frame, validate_quality
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)

INDEX_DAILY_TABLE = "index_daily"


def select_index_codes(
    *,
    start_date: date,
    end_date: date,
    ctx: SyncContext,
) -> list[str]:
    """Return configured index codes whose list_date/exp_date cover [start_date, end_date].

    Codes follow the order configured in STOCK_SYNC_INDEX_DAILY_CODES. The filter
    is ``list_date IS NULL OR list_date <= end_date`` AND ``exp_date IS NULL OR exp_date >= start_date``.
    """
    configured = ctx.settings.index_daily_codes
    if not configured:
        raise StockSyncError(
            "STOCK_SYNC_INDEX_DAILY_CODES is empty; configure index codes before syncing index_daily"
        )

    with ctx.engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT ts_code, list_date, exp_date
                FROM index_basic
                WHERE ts_code = ANY(:codes)
                """
            ),
            {"codes": list(configured)},
        ).all()

    eligibility = {
        row.ts_code: _is_code_eligible(row.list_date, row.exp_date, start_date, end_date)
        for row in rows
    }

    selected = [code for code in configured if eligibility.get(code, False)]
    if not selected:
        raise StockSyncError(
            "no eligible index codes found in index_basic for the requested range; "
            "run stock-sync refresh-index-basic or update STOCK_SYNC_INDEX_DAILY_CODES"
        )
    return selected


def _is_code_eligible(
    list_date: date | None,
    exp_date: date | None,
    start_date: date,
    end_date: date,
) -> bool:
    if list_date is not None and list_date > end_date:
        return False
    if exp_date is not None and exp_date < start_date:
        return False
    return True


def sync_index_daily(
    trade_date: date,
    *,
    force: bool = False,
    decompress: bool = False,
    run_id: int | None = None,
    reset_stale: bool = True,
    ctx: SyncContext | None = None,
) -> MarketSyncResult:
    """Sync index_daily for one trading day across the configured index pool."""
    table_name = INDEX_DAILY_TABLE
    ctx = ctx or SyncContext.default()
    engine = ctx.engine

    if reset_stale:
        reset_count = reset_running_tasks(table_name, engine=engine)
        if reset_count:
            logger.warning(
                "stale_running_tasks_reset",
                extra={"event": "stale_running_tasks_reset", "table_name": table_name, "row_count": reset_count},
            )

    owns_run = run_id is None
    run_id = run_id or start_sync_run("sync-index-daily", mode="single-day", engine=engine)
    started = time.perf_counter()

    try:
        with engine.begin() as conn:
            if not is_open_trade_date(conn, trade_date):
                mark_task_running(conn, table_name, trade_date, run_id)
                mark_task_finished(conn, table_name, trade_date, TaskStatus.SKIPPED, row_count=0, error_message="non-trading day")
                if owns_run:
                    finish_sync_run(run_id, TaskStatus.SKIPPED, engine=engine)
                return MarketSyncResult(table_name, trade_date, TaskStatus.SKIPPED, 0, run_id)

            existing_status = get_task_status(conn, table_name, trade_date)
            if existing_status == TaskStatus.SUCCESS and not force:
                if owns_run:
                    finish_sync_run(run_id, TaskStatus.SKIPPED, engine=engine)
                return MarketSyncResult(table_name, trade_date, TaskStatus.SKIPPED, 0, run_id)

            mark_task_running(conn, table_name, trade_date, run_id)

        codes = select_index_codes(start_date=trade_date, end_date=trade_date, ctx=ctx)

        api_started = time.perf_counter()
        frames: list[pd.DataFrame] = []
        api_date = to_api_date(trade_date)
        for code in codes:
            raw = ctx.client.fetch_index_daily(ts_code=code, trade_date=api_date)
            if raw.empty:
                logger.warning(
                    "index_daily_code_empty",
                    extra={
                        "event": "index_daily_code_empty",
                        "ts_code": code,
                        "trade_date": trade_date.isoformat(),
                    },
                )
                continue
            frames.append(raw)
        api_latency_ms = elapsed_ms(api_started)

        df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=MARKET_DATASETS[table_name].expected_columns)
        df = normalize_frame(table_name, df)
        ensure_not_empty_for_trading_day(table_name, df, trade_date)
        validate_quality(table_name, df, expected_trade_date=trade_date)

        db_started = time.perf_counter()
        with engine.begin() as conn:
            chunks = ensure_rewrite_allowed(
                conn,
                table_name,
                trade_date,
                trade_date,
                allow_decompress=decompress,
            )
            if chunks:
                decompress_chunks(conn, chunks)
            row_count = replace_trade_date(conn, table_name, trade_date, df)
            mark_task_finished(conn, table_name, trade_date, TaskStatus.SUCCESS, row_count=row_count)
        db_write_latency_ms = elapsed_ms(db_started)

        if owns_run:
            finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "sync_index_daily_success",
            extra={
                "event": "sync_index_daily_success",
                "table_name": table_name,
                "trade_date": trade_date.isoformat(),
                "row_count": row_count,
                "run_id": run_id,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return MarketSyncResult(table_name, trade_date, TaskStatus.SUCCESS, row_count, run_id)
    except WaitingDataError as exc:
        with engine.begin() as conn:
            mark_task_finished(conn, table_name, trade_date, TaskStatus.WAITING_DATA, row_count=0, error_message=str(exc))
        if owns_run:
            finish_sync_run(run_id, TaskStatus.WAITING_DATA, str(exc), engine=engine)
        raise
    except Exception as exc:
        with engine.begin() as conn:
            mark_task_finished(conn, table_name, trade_date, TaskStatus.FAILED, row_count=0, error_message=str(exc))
        if owns_run:
            finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        raise


def backfill_index_daily(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    force: bool = False,
    decompress: bool = False,
    ctx: SyncContext | None = None,
) -> BackfillResult:
    """Backfill index_daily over open trading days using per-code range fetches."""
    table_name = INDEX_DAILY_TABLE
    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    start_date = start_date or ctx.settings.default_start_date
    end_date = end_date or latest_open_trade_date(engine=engine)

    if start_date > end_date:
        raise BackfillError(
            f"backfill start date {start_date.isoformat()} is after end date {end_date.isoformat()}"
        )
    if not trade_cal_has_rows(engine=engine):
        raise BackfillError("trade_cal is empty; run stock-sync refresh-trade-cal before backfilling market tables")

    reset_count = reset_running_tasks(table_name, engine=engine)
    if reset_count:
        logger.warning(
            "stale_running_tasks_reset",
            extra={"event": "stale_running_tasks_reset", "table_name": table_name, "row_count": reset_count},
        )

    run_id = start_sync_run("backfill-index-daily", mode="backfill", engine=engine)
    status_counts: Counter[str] = Counter()
    trade_dates = open_trade_dates_between(start_date, end_date, engine=engine)
    started = time.perf_counter()
    current_trade_date: date | None = None

    try:
        codes = select_index_codes(start_date=start_date, end_date=end_date, ctx=ctx)

        # Fetch each code once across the full range, then bucket by trade_date.
        api_started = time.perf_counter()
        api_start = to_api_date(start_date)
        api_end = to_api_date(end_date)
        frames: list[pd.DataFrame] = []
        for code in codes:
            raw = ctx.client.fetch_index_daily_range(ts_code=code, start_date=api_start, end_date=api_end)
            if raw.empty:
                logger.warning(
                    "index_daily_code_range_empty",
                    extra={
                        "event": "index_daily_code_range_empty",
                        "ts_code": code,
                        "start_date": start_date.isoformat(),
                        "end_date": end_date.isoformat(),
                    },
                )
                continue
            frames.append(raw)
        api_latency_ms = elapsed_ms(api_started)

        combined = (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame(columns=MARKET_DATASETS[table_name].expected_columns)
        )
        combined = normalize_frame(table_name, combined)
        by_date: dict[date, pd.DataFrame] = (
            {trade_date: group.reset_index(drop=True) for trade_date, group in combined.groupby("trade_date")}
            if not combined.empty
            else {}
        )

        for trade_date in trade_dates:
            current_trade_date = trade_date
            result = _process_backfill_trade_date(
                trade_date=trade_date,
                day_df=by_date.get(trade_date, pd.DataFrame(columns=MARKET_DATASETS[table_name].expected_columns)),
                force=force,
                decompress=decompress,
                run_id=run_id,
                ctx=ctx,
            )
            status_counts[result.status] += 1

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "backfill_index_daily_success",
            extra={
                "event": "backfill_index_daily_success",
                "table_name": table_name,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "total_dates": len(trade_dates),
                "run_id": run_id,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
            },
        )
        return BackfillResult(
            table_name=table_name,
            start_date=start_date,
            end_date=end_date,
            total_dates=len(trade_dates),
            status_counts=dict(status_counts),
            run_id=run_id,
        )
    except WaitingDataError as exc:
        message = _failure_message(table_name, current_trade_date, exc)
        finish_sync_run(run_id, TaskStatus.WAITING_DATA, message, engine=engine)
        raise BackfillError(message) from exc
    except Exception as exc:
        message = _failure_message(table_name, current_trade_date, exc)
        finish_sync_run(run_id, TaskStatus.FAILED, message, engine=engine)
        raise BackfillError(message) from exc


def _process_backfill_trade_date(
    *,
    trade_date: date,
    day_df: pd.DataFrame,
    force: bool,
    decompress: bool,
    run_id: int,
    ctx: SyncContext,
) -> MarketSyncResult:
    table_name = INDEX_DAILY_TABLE
    engine = ctx.engine

    with engine.begin() as conn:
        existing_status = get_task_status(conn, table_name, trade_date)
        if existing_status == TaskStatus.SUCCESS and not force:
            return MarketSyncResult(table_name, trade_date, TaskStatus.SKIPPED, 0, run_id)
        mark_task_running(conn, table_name, trade_date, run_id)

    try:
        if day_df.empty:
            raise WaitingDataError(
                f"{table_name} has no data for trading day {trade_date.isoformat()}"
            )
        validate_quality(table_name, day_df, expected_trade_date=trade_date)

        with engine.begin() as conn:
            chunks = ensure_rewrite_allowed(
                conn,
                table_name,
                trade_date,
                trade_date,
                allow_decompress=decompress,
            )
            if chunks:
                decompress_chunks(conn, chunks)
            row_count = replace_trade_date(conn, table_name, trade_date, day_df)
            mark_task_finished(conn, table_name, trade_date, TaskStatus.SUCCESS, row_count=row_count)
        return MarketSyncResult(table_name, trade_date, TaskStatus.SUCCESS, row_count, run_id)
    except WaitingDataError as exc:
        with engine.begin() as conn:
            mark_task_finished(conn, table_name, trade_date, TaskStatus.WAITING_DATA, row_count=0, error_message=str(exc))
        raise
    except Exception as exc:
        with engine.begin() as conn:
            mark_task_finished(conn, table_name, trade_date, TaskStatus.FAILED, row_count=0, error_message=str(exc))
        raise


def _failure_message(table_name: str, trade_date: date | None, exc: Exception) -> str:
    where = trade_date.isoformat() if trade_date is not None else "<no-date>"
    return f"{table_name} backfill stopped at {where}: {exc}"
