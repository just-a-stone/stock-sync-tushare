from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy.engine import Engine

from stock_sync.db.runs import finish_sync_run, start_sync_run
from stock_sync.db.state import get_task_status, is_open_trade_date, mark_task_finished, mark_task_running, reset_running_tasks
from stock_sync.db.timescale import decompress_chunks, ensure_rewrite_allowed
from stock_sync.db.writer import replace_trade_date
from stock_sync.exceptions import WaitingDataError
from stock_sync.sync.context import SyncContext
from stock_sync.sync.dates import to_api_date
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.sync.timing import elapsed_ms, elapsed_seconds
from stock_sync.sync.validation import ensure_not_empty_for_trading_day, normalize_frame, validate_quality
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MarketSyncResult:
    table_name: str
    trade_date: date
    status: TaskStatus
    row_count: int
    run_id: int


def sync_daily(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("daily", **kwargs)


def sync_adj_factor(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("adj_factor", **kwargs)


def sync_daily_basic(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("daily_basic", **kwargs)


def sync_stk_limit(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("stk_limit", **kwargs)


def sync_limit_list_d(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("limit_list_d", **kwargs)


def sync_limit_list_ths(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("limit_list_ths", **kwargs)


def sync_limit_cpt_list(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("limit_cpt_list", **kwargs)


def sync_suspend_d(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("suspend_d", **kwargs)


def sync_stock_st(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("stock_st", **kwargs)


def sync_margin_detail(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("margin_detail", **kwargs)


def sync_ths_daily(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("ths_daily", **kwargs)


def sync_dc_index(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("dc_index", **kwargs)


def sync_dc_daily(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("dc_daily", **kwargs)


def sync_ths_member(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("ths_member", **kwargs)


def sync_dc_member(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("dc_member", **kwargs)


def sync_moneyflow(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("moneyflow", **kwargs)


def sync_moneyflow_dc(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("moneyflow_dc", **kwargs)


def sync_moneyflow_ths(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("moneyflow_ths", **kwargs)


def sync_moneyflow_cnt_ths(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("moneyflow_cnt_ths", **kwargs)


def sync_moneyflow_ind_ths(**kwargs: object) -> MarketSyncResult:
    return sync_market_table("moneyflow_ind_ths", **kwargs)


def sync_market_table(
    table_name: str,
    trade_date: date,
    *,
    force: bool = False,
    decompress: bool = False,
    run_id: int | None = None,
    reset_stale: bool = True,
    ctx: SyncContext | None = None,
) -> MarketSyncResult:
    if table_name == "index_daily":
        from stock_sync.sync.index_daily import sync_index_daily

        return sync_index_daily(
            trade_date,
            force=force,
            decompress=decompress,
            run_id=run_id,
            reset_stale=reset_stale,
            ctx=ctx,
        )
    if table_name in {"ths_member", "dc_member"}:
        from stock_sync.sync.sector_member import sync_sector_member

        return sync_sector_member(
            table_name,
            trade_date,
            force=force,
            decompress=decompress,
            run_id=run_id,
            reset_stale=reset_stale,
            ctx=ctx,
        )

    dataset = MARKET_DATASETS[table_name]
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
        df = ctx.client.fetch_market(dataset, to_api_date(trade_date))
        api_latency_ms = elapsed_ms(api_started)
        df = normalize_frame(table_name, df)
        if not dataset.allow_empty:
            ensure_not_empty_for_trading_day(table_name, df, trade_date)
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
            "sync_market_table_success",
            extra={
                "event": "sync_market_table_success",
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
