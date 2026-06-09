from __future__ import annotations

import logging
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date

from stock_sync.db.runs import finish_sync_run, start_sync_run
from stock_sync.db.state import latest_open_trade_date, open_trade_dates_between, reset_running_tasks, trade_cal_has_rows
from stock_sync.exceptions import StockSyncError, WaitingDataError
from stock_sync.sync.context import SyncContext
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.sync.market import MarketSyncResult, sync_market_table
from stock_sync.sync.status import MARKET_TABLE_START_DATES
from stock_sync.sync.timing import elapsed_seconds
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackfillResult:
    table_name: str
    start_date: date
    end_date: date
    total_dates: int
    status_counts: dict[str, int]
    run_id: int


class BackfillError(StockSyncError):
    """Raised when a backfill run stops before completing the requested range."""


def backfill_daily(**kwargs: object) -> BackfillResult:
    return backfill_market_table("daily", **kwargs)


def backfill_adj_factor(**kwargs: object) -> BackfillResult:
    return backfill_market_table("adj_factor", **kwargs)


def backfill_daily_basic(**kwargs: object) -> BackfillResult:
    return backfill_market_table("daily_basic", **kwargs)


def backfill_stk_limit(**kwargs: object) -> BackfillResult:
    return backfill_market_table("stk_limit", **kwargs)


def backfill_limit_list_d(**kwargs: object) -> BackfillResult:
    return backfill_market_table("limit_list_d", **kwargs)


def backfill_limit_list_ths(**kwargs: object) -> BackfillResult:
    return backfill_market_table("limit_list_ths", **kwargs)


def backfill_limit_cpt_list(**kwargs: object) -> BackfillResult:
    return backfill_market_table("limit_cpt_list", **kwargs)


def backfill_suspend_d(**kwargs: object) -> BackfillResult:
    return backfill_market_table("suspend_d", **kwargs)


def backfill_stock_st(**kwargs: object) -> BackfillResult:
    return backfill_market_table("stock_st", **kwargs)


def backfill_margin_detail(**kwargs: object) -> BackfillResult:
    return backfill_market_table("margin_detail", **kwargs)


def backfill_ths_daily(**kwargs: object) -> BackfillResult:
    return backfill_market_table("ths_daily", **kwargs)


def backfill_dc_index(**kwargs: object) -> BackfillResult:
    return backfill_market_table("dc_index", **kwargs)


def backfill_dc_daily(**kwargs: object) -> BackfillResult:
    return backfill_market_table("dc_daily", **kwargs)


def backfill_ths_member(**kwargs: object) -> BackfillResult:
    return backfill_market_table("ths_member", **kwargs)


def backfill_dc_member(**kwargs: object) -> BackfillResult:
    return backfill_market_table("dc_member", **kwargs)


def backfill_moneyflow(**kwargs: object) -> BackfillResult:
    return backfill_market_table("moneyflow", **kwargs)


def backfill_moneyflow_dc(**kwargs: object) -> BackfillResult:
    return backfill_market_table("moneyflow_dc", **kwargs)


def backfill_moneyflow_ths(**kwargs: object) -> BackfillResult:
    return backfill_market_table("moneyflow_ths", **kwargs)


def backfill_moneyflow_cnt_ths(**kwargs: object) -> BackfillResult:
    return backfill_market_table("moneyflow_cnt_ths", **kwargs)


def backfill_moneyflow_ind_ths(**kwargs: object) -> BackfillResult:
    return backfill_market_table("moneyflow_ind_ths", **kwargs)


def backfill_market_table(
    table_name: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    force: bool = False,
    decompress: bool = False,
    ctx: SyncContext | None = None,
) -> BackfillResult:
    if table_name == "index_daily":
        from stock_sync.sync.index_daily import backfill_index_daily

        return backfill_index_daily(
            start_date=start_date,
            end_date=end_date,
            force=force,
            decompress=decompress,
            ctx=ctx,
        )
    if table_name in {"ths_member", "dc_member"}:
        from stock_sync.sync.sector_member import backfill_sector_member

        return backfill_sector_member(
            table_name,
            start_date=start_date,
            end_date=end_date,
            force=force,
            decompress=decompress,
            ctx=ctx,
        )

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

    command = f"backfill-{table_name.replace('_', '-')}"
    run_id = start_sync_run(command, mode="backfill", engine=engine)
    status_counts: Counter[str] = Counter()
    trade_dates = open_trade_dates_between(start_date, end_date, engine=engine)
    current_trade_date: date | None = None
    started = time.perf_counter()

    try:
        for trade_date in trade_dates:
            current_trade_date = trade_date
            result = sync_market_table(
                table_name,
                trade_date,
                force=force,
                decompress=decompress,
                run_id=run_id,
                reset_stale=False,
                ctx=ctx,
            )
            _record_status(status_counts, result)

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "backfill_market_table_success",
            extra={
                "event": "backfill_market_table_success",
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


def _record_status(status_counts: Counter[str], result: MarketSyncResult) -> None:
    status_counts[result.status] += 1


def _failure_message(table_name: str, trade_date: date | None, exc: Exception) -> str:
    where = trade_date.isoformat() if trade_date is not None else "<no-date>"
    return f"{table_name} backfill stopped at {where}: {exc}"


@dataclass(frozen=True)
class AllBackfillResult:
    results: dict[str, BackfillResult]
    errors: dict[str, str]

    @property
    def all_succeeded(self) -> bool:
        return not self.errors


def backfill_all_market_tables(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    force: bool = False,
    decompress: bool = False,
    ctx: SyncContext | None = None,
) -> AllBackfillResult:
    """Backfill every dataset in MARKET_DATASETS concurrently, one worker per table.

    SQLAlchemy Engine and TushareClient are thread-safe; each worker still
    creates its own sync_run row and writes only to its own market table and
    sync_task_state rows, so workers do not contend.
    """
    from stock_sync.sync.index_daily import INDEX_DAILY_TABLE, backfill_index_daily

    ctx = ctx or SyncContext.default()
    results: dict[str, BackfillResult] = {}
    errors: dict[str, str] = {}

    def _submit(executor: ThreadPoolExecutor, name: str):
        if name == INDEX_DAILY_TABLE:
            return executor.submit(
                backfill_index_daily,
                start_date=start_date,
                end_date=end_date,
                force=force,
                decompress=decompress,
                ctx=ctx,
            )
        if name in {"ths_member", "dc_member"}:
            from stock_sync.sync.sector_member import backfill_sector_member

            return executor.submit(
                backfill_sector_member,
                name,
                start_date=start_date,
                end_date=end_date,
                force=force,
                decompress=decompress,
                ctx=ctx,
            )
        return executor.submit(
            backfill_market_table,
            name,
            start_date=start_date,
            end_date=end_date,
            force=force,
            decompress=decompress,
            ctx=ctx,
        )

    with ThreadPoolExecutor(max_workers=len(MARKET_DATASETS)) as executor:
        futures = {_submit(executor, name): name for name in MARKET_DATASETS}
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
            except BackfillError as exc:
                errors[name] = str(exc)

    return AllBackfillResult(results=results, errors=errors)
