from __future__ import annotations

import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy import text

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
from stock_sync.exceptions import StockSyncError, WaitingDataError
from stock_sync.sync.backfill import BackfillError, BackfillResult
from stock_sync.sync.context import SyncContext
from stock_sync.sync.dates import to_api_date
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.sync.market import MarketSyncResult
from stock_sync.sync.status import MARKET_TABLE_START_DATES
from stock_sync.sync.timing import elapsed_ms, elapsed_seconds
from stock_sync.sync.validation import normalize_frame, validate_quality
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)

SECTOR_MEMBER_TABLES = {"ths_member", "dc_member"}


def select_ths_index_codes(ctx: SyncContext) -> list[str]:
    with ctx.engine.connect() as conn:
        rows = conn.execute(
            text("SELECT ts_code FROM ths_index ORDER BY ts_code")
        ).scalars().all()
    if not rows:
        raise StockSyncError("ths_index is empty; run stock-sync refresh-ths-index before syncing ths_member")
    return [str(row) for row in rows]


def select_dc_index_codes(trade_date: date, ctx: SyncContext) -> list[str]:
    with ctx.engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT ts_code
                FROM dc_index
                WHERE trade_date = :trade_date
                ORDER BY ts_code
                """
            ),
            {"trade_date": trade_date},
        ).scalars().all()
    if not rows:
        raise StockSyncError(
            "dc_index has no rows for "
            f"{trade_date.isoformat()}; run stock-sync sync-dc-index --date {trade_date.isoformat()} "
            "before syncing dc_member"
        )
    return [str(row) for row in rows]


def sync_sector_member(
    table_name: str,
    trade_date: date,
    *,
    force: bool = False,
    decompress: bool = False,
    run_id: int | None = None,
    reset_stale: bool = True,
    ctx: SyncContext | None = None,
) -> MarketSyncResult:
    if table_name not in SECTOR_MEMBER_TABLES:
        raise StockSyncError(f"unsupported sector member table: {table_name}")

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
    run_id = run_id or start_sync_run(f"sync-{table_name.replace('_', '-')}", mode="single-day", engine=engine)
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

        api_started = time.perf_counter()
        df = _fetch_members(table_name, trade_date, ctx)
        api_latency_ms = elapsed_ms(api_started)
        df = normalize_frame(table_name, df)
        validate_quality(table_name, df, expected_trade_date=trade_date if not df.empty else None)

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
            "sync_sector_member_success",
            extra={
                "event": "sync_sector_member_success",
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


def backfill_sector_member(
    table_name: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    force: bool = False,
    decompress: bool = False,
    ctx: SyncContext | None = None,
) -> BackfillResult:
    if table_name not in SECTOR_MEMBER_TABLES:
        raise StockSyncError(f"unsupported sector member table: {table_name}")

    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    start_date = start_date or ctx.settings.default_start_date
    start_date = max(start_date, MARKET_TABLE_START_DATES[table_name])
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

    run_id = start_sync_run(f"backfill-{table_name.replace('_', '-')}", mode="backfill", engine=engine)
    status_counts: Counter[str] = Counter()
    trade_dates = open_trade_dates_between(start_date, end_date, engine=engine)
    current_trade_date: date | None = None
    started = time.perf_counter()

    try:
        for trade_date in trade_dates:
            current_trade_date = trade_date
            result = sync_sector_member(
                table_name,
                trade_date,
                force=force,
                decompress=decompress,
                run_id=run_id,
                reset_stale=False,
                ctx=ctx,
            )
            status_counts[result.status] += 1

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "backfill_sector_member_success",
            extra={
                "event": "backfill_sector_member_success",
                "table_name": table_name,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "total_dates": len(trade_dates),
                "run_id": run_id,
                "duration_seconds": elapsed_seconds(started),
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


def _fetch_members(table_name: str, trade_date: date, ctx: SyncContext) -> pd.DataFrame:
    dataset = MARKET_DATASETS[table_name]
    api_date = to_api_date(trade_date)
    if table_name == "ths_member":
        codes = select_ths_index_codes(ctx)
        fetch = ctx.client.fetch_ths_member
    else:
        codes = select_dc_index_codes(trade_date, ctx)
        fetch = ctx.client.fetch_dc_member

    frames: list[pd.DataFrame] = []
    for code in codes:
        raw = fetch(ts_code=code, trade_date=api_date)
        if raw.empty:
            logger.warning(
                "sector_member_code_empty",
                extra={
                    "event": "sector_member_code_empty",
                    "table_name": table_name,
                    "ts_code": code,
                    "trade_date": trade_date.isoformat(),
                },
            )
            continue
        frames.append(raw)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=dataset.expected_columns)


def _failure_message(table_name: str, trade_date: date | None, exc: Exception) -> str:
    where = trade_date.isoformat() if trade_date is not None else "<no-date>"
    return f"{table_name} backfill stopped at {where}: {exc}"
