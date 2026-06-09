"""Sync flow for periodic (reporting-period keyed) datasets.

These datasets are keyed by ``end_date`` (fiscal quarter end), not by
``trade_date``. The Tushare ``*_vip`` endpoints accept a ``period`` parameter
and return all stocks for that quarter in one batch.

Task tracking reuses ``sync_task_state``; the ``trade_date`` column stores
the period-end date (e.g. ``2025-03-31``). The five-state lifecycle is
unchanged. Writes follow the same delete-then-insert pattern as market
tables, but the delete predicate is ``end_date = :period_end`` so any
restated rows for that period are absorbed on re-sync.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from stock_sync.db.runs import finish_sync_run, start_sync_run
from stock_sync.db.state import (
    SHANGHAI_TZ,
    get_task_status,
    mark_task_finished,
    mark_task_running,
    reset_running_tasks,
)
from stock_sync.db.writer import replace_period
from stock_sync.exceptions import DataQualityError
from stock_sync.sync.backfill import BackfillError, BackfillResult
from stock_sync.sync.context import SyncContext
from stock_sync.sync.dates import to_api_date
from stock_sync.sync.datasets import PERIODIC_DATASETS
from stock_sync.sync.timing import elapsed_ms, elapsed_seconds
from stock_sync.sync.validation import convert_date_columns, validate_columns, validate_quality
from stock_sync.task_status import TaskStatus

logger = logging.getLogger(__name__)

_DROP_ROWS_WITH_MISSING_KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "fina_indicator": ("ann_date",),
}


@dataclass(frozen=True)
class PeriodicSyncResult:
    table_name: str
    period_end: date
    status: TaskStatus
    row_count: int
    run_id: int


def sync_periodic_table(
    table_name: str,
    period_end: date,
    *,
    force: bool = False,
    run_id: int | None = None,
    reset_stale: bool = True,
    ctx: SyncContext | None = None,
) -> PeriodicSyncResult:
    dataset = PERIODIC_DATASETS[table_name]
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
    run_id = run_id or start_sync_run(
        f"sync-{table_name.replace('_', '-')}", mode="single-period", engine=engine
    )
    started = time.perf_counter()
    try:
        with engine.begin() as conn:
            existing_status = get_task_status(conn, table_name, period_end)
            if existing_status == TaskStatus.SUCCESS and not force:
                if owns_run:
                    finish_sync_run(run_id, TaskStatus.SKIPPED, engine=engine)
                return PeriodicSyncResult(table_name, period_end, TaskStatus.SKIPPED, 0, run_id)

            mark_task_running(conn, table_name, period_end, run_id)

        api_started = time.perf_counter()
        df = ctx.client.fetch_periodic(dataset, to_api_date(period_end))
        api_latency_ms = elapsed_ms(api_started)
        # update_flag is part of fina_indicator's UNIQUE key; Postgres treats
        # NULL as distinct, so a null here would silently allow duplicates.
        # Coerce to '0' (original filing) before validation.
        if "update_flag" in df.columns:
            df["update_flag"] = df["update_flag"].fillna("0")
        df = _normalize_periodic_frame(table_name, df, period_end)
        validate_quality(table_name, df)

        db_started = time.perf_counter()
        with engine.begin() as conn:
            row_count = replace_period(conn, table_name, dataset.period_column, period_end, df)
            mark_task_finished(conn, table_name, period_end, TaskStatus.SUCCESS, row_count=row_count)
        db_write_latency_ms = elapsed_ms(db_started)

        if owns_run:
            finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "sync_periodic_table_success",
            extra={
                "event": "sync_periodic_table_success",
                "table_name": table_name,
                "period_end": period_end.isoformat(),
                "row_count": row_count,
                "run_id": run_id,
                "duration_seconds": elapsed_seconds(started),
                "api_latency_ms": api_latency_ms,
                "db_write_latency_ms": db_write_latency_ms,
            },
        )
        return PeriodicSyncResult(table_name, period_end, TaskStatus.SUCCESS, row_count, run_id)
    except Exception as exc:
        with engine.begin() as conn:
            mark_task_finished(conn, table_name, period_end, TaskStatus.FAILED, row_count=0, error_message=str(exc))
        if owns_run:
            finish_sync_run(run_id, TaskStatus.FAILED, str(exc), engine=engine)
        raise


def recent_quarter_ends(n: int, reference: date | None = None) -> list[date]:
    """Return the latest ``n`` fiscal quarter-end dates on or before ``reference``.

    Quarter-ends are 03-31, 06-30, 09-30, 12-31. Result is in ascending order
    (oldest first). Default reference is *today in Asia/Shanghai* — A-share
    fiscal-period semantics; using local time risks a one-day shift near
    midnight on non-Shanghai hosts.
    """
    if n <= 0:
        raise ValueError("n must be positive")
    reference = reference or datetime.now(SHANGHAI_TZ).date()
    quarter_ends = (
        (12, 31),
        (9, 30),
        (6, 30),
        (3, 31),
    )
    result: list[date] = []
    year = reference.year
    while len(result) < n:
        for month, day in quarter_ends:
            candidate = date(year, month, day)
            if candidate <= reference:
                result.append(candidate)
                if len(result) >= n:
                    break
        year -= 1
    return sorted(result)


def backfill_periodic_table(
    table_name: str,
    *,
    start_period: date | None = None,
    end_period: date | None = None,
    periods: int | None = None,
    force: bool = False,
    ctx: SyncContext | None = None,
) -> BackfillResult:
    """Backfill a periodic table by reporting period.

    Two ways to specify the range:
    - ``periods=N``: refresh the most recent N quarter-ends (default behavior).
    - ``start_period`` / ``end_period``: refresh all quarter-ends in [start, end].

    When ``periods`` is set, ``force=True`` is implied — the whole point of
    "refresh recent N periods" is to absorb restatements regardless of the
    current sync_task_state.
    """
    if (periods is not None) and (start_period is not None or end_period is not None):
        raise ValueError("provide either periods or start_period/end_period, not both")
    if periods is None and (start_period is None or end_period is None):
        raise ValueError("provide either periods or both start_period and end_period")

    ctx = ctx or SyncContext.default()
    engine = ctx.engine

    if periods is not None:
        target_periods = recent_quarter_ends(periods)
        effective_force = True
    else:
        assert start_period is not None and end_period is not None  # narrowed by guards above
        target_periods = _quarter_ends_between(start_period, end_period)
        effective_force = force

    if not target_periods:
        raise BackfillError(f"{table_name} backfill: no quarter-ends in the requested range")

    reset_count = reset_running_tasks(table_name, engine=engine)
    if reset_count:
        logger.warning(
            "stale_running_tasks_reset",
            extra={"event": "stale_running_tasks_reset", "table_name": table_name, "row_count": reset_count},
        )

    command = f"backfill-{table_name.replace('_', '-')}"
    run_id = start_sync_run(command, mode="backfill-periodic", engine=engine)
    status_counts: Counter[str] = Counter()
    current_period: date | None = None
    started = time.perf_counter()

    try:
        for period_end in target_periods:
            current_period = period_end
            result = sync_periodic_table(
                table_name,
                period_end,
                force=effective_force,
                run_id=run_id,
                reset_stale=False,
                ctx=ctx,
            )
            status_counts[result.status] += 1

        finish_sync_run(run_id, TaskStatus.SUCCESS, engine=engine)
        logger.info(
            "backfill_periodic_table_success",
            extra={
                "event": "backfill_periodic_table_success",
                "table_name": table_name,
                "start_period": target_periods[0].isoformat(),
                "end_period": target_periods[-1].isoformat(),
                "total_periods": len(target_periods),
                "run_id": run_id,
                "duration_seconds": elapsed_seconds(started),
            },
        )
        return BackfillResult(
            table_name=table_name,
            start_date=target_periods[0],
            end_date=target_periods[-1],
            total_dates=len(target_periods),
            status_counts=dict(status_counts),
            run_id=run_id,
        )
    except Exception as exc:
        message = _failure_message(table_name, current_period, exc)
        finish_sync_run(run_id, TaskStatus.FAILED, message, engine=engine)
        raise BackfillError(message) from exc


def backfill_all_periodic_tables(
    *,
    periods: int = 4,
    ctx: SyncContext | None = None,
) -> dict[str, BackfillResult]:
    """Backfill every periodic table sequentially.

    Sequential rather than parallel: each Tushare ``_vip`` call returns ~5000
    rows and the API rate-limit budget matters more than wall-clock here.
    Failures abort the loop and surface the original exception.
    """
    ctx = ctx or SyncContext.default()
    results: dict[str, BackfillResult] = {}
    for table_name in PERIODIC_DATASETS:
        results[table_name] = backfill_periodic_table(
            table_name,
            periods=periods,
            ctx=ctx,
        )
    return results


def _quarter_ends_between(start: date, end: date) -> list[date]:
    quarter_ends = ((3, 31), (6, 30), (9, 30), (12, 31))
    result: list[date] = []
    for year in range(start.year, end.year + 1):
        for month, day in quarter_ends:
            candidate = date(year, month, day)
            if start <= candidate <= end:
                result.append(candidate)
    return result


def _normalize_periodic_frame(table_name: str, df: pd.DataFrame, period_end: date) -> pd.DataFrame:
    df = validate_columns(table_name, df)
    df = convert_date_columns(table_name, df)
    return _drop_rows_with_missing_allowed_keys(table_name, df, period_end)


def _drop_rows_with_missing_allowed_keys(table_name: str, df: pd.DataFrame, period_end: date) -> pd.DataFrame:
    columns = _DROP_ROWS_WITH_MISSING_KEY_COLUMNS.get(table_name, ())
    if df.empty or not columns:
        return df

    mask = df.loc[:, list(columns)].isna().any(axis=1)
    if not mask.any():
        return df

    dropped = df.loc[mask]
    sample_codes = sorted(str(code) for code in dropped["ts_code"].dropna().unique()[:5])
    logger.warning(
        "periodic_rows_with_missing_keys_dropped",
        extra={
            "event": "periodic_rows_with_missing_keys_dropped",
            "table_name": table_name,
            "period_end": period_end.isoformat(),
            "columns": columns,
            "row_count": int(mask.sum()),
            "sample_ts_codes": sample_codes,
        },
    )

    kept = df.loc[~mask].copy()
    if kept.empty:
        raise DataQualityError(
            f"{table_name}.{', '.join(columns)} contains null values for all rows in {period_end.isoformat()}"
        )
    return kept


def _failure_message(table_name: str, period_end: date | None, exc: Exception) -> str:
    where = period_end.isoformat() if period_end is not None else "<no-period>"
    return f"{table_name} backfill stopped at {where}: {exc}"
