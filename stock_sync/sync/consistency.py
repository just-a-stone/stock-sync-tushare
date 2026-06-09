from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.sync.context import SyncContext
from stock_sync.sync.datasets import MARKET_DATASETS, MarketDataset
from stock_sync.sync.status import (
    MARKET_TABLES,
    MARKET_TABLE_START_DATES,
    MarketDayStatus,
    all_market_gaps,
    market_day_status,
)
from stock_sync.sync.validation import normalize_frame
from stock_sync.task_status import TaskStatus


NUMERIC_COMPARISON_TOLERANCE = Decimal("1e-8")


CONSISTENCY_CHECK_TABLES: tuple[str, ...] = tuple(
    name for name, dataset in MARKET_DATASETS.items() if dataset.consistency_check
)


class MarketDataClient(Protocol):
    def fetch_market(self, dataset: MarketDataset, trade_date: str) -> pd.DataFrame: ...


@dataclass(frozen=True)
class ConsistencyComparison:
    table_name: str
    trade_date: date
    status: str
    row_count: int
    reason: str | None = None

    @property
    def is_ok(self) -> bool:
        return self.status == "ok"


@dataclass(frozen=True)
class ConsistencyReport:
    start_date: date
    end_date: date
    sample_dates: tuple[date, ...]
    tables: tuple[str, ...]
    gaps: tuple[MarketDayStatus, ...]
    comparisons: tuple[ConsistencyComparison, ...]

    @property
    def passed(self) -> bool:
        return not self.gaps and all(comparison.is_ok for comparison in self.comparisons)


def check_consistency(
    *,
    start_date: date,
    end_date: date,
    tables: tuple[str, ...] = CONSISTENCY_CHECK_TABLES,
    fixed_sample_count: int = 5,
    recent_random_size: int = 3,
    history_random_size: int = 5,
    recent_window: int = 30,
    fail_on_gap: bool = True,
    seed: int | None = None,
    ctx: SyncContext | None = None,
) -> ConsistencyReport:
    tables = validate_market_tables(tables)
    ctx = ctx or SyncContext.default()
    engine = ctx.engine
    client = ctx.client
    seed = seed if seed is not None else int(end_date.strftime("%Y%m%d"))

    gaps: tuple[MarketDayStatus, ...] = ()
    if fail_on_gap:
        gaps = tuple(_market_gaps_for_tables(engine, start_date, end_date, tables))

    complete_dates = _complete_trade_dates(engine, start_date, end_date, tables)
    sample_dates = _sample_dates(
        complete_dates,
        fixed_sample_count=fixed_sample_count,
        recent_random_size=recent_random_size,
        history_random_size=history_random_size,
        recent_window=recent_window,
        seed=seed,
    )

    comparisons: list[ConsistencyComparison] = []
    for table_name in tables:
        for trade_date in sample_dates:
            comparisons.append(_compare_market_day(engine, client, table_name, trade_date, ctx=ctx))

    return ConsistencyReport(
        start_date=start_date,
        end_date=end_date,
        sample_dates=tuple(sample_dates),
        tables=tables,
        gaps=gaps,
        comparisons=tuple(comparisons),
    )


def validate_market_tables(tables: tuple[str, ...]) -> tuple[str, ...]:
    unknown = [table for table in tables if table not in MARKET_TABLES]
    if unknown:
        raise ValueError(f"unknown market table(s): {', '.join(unknown)}")
    if not tables:
        raise ValueError("at least one market table is required")
    return tables


def parse_market_tables(value: str | None) -> tuple[str, ...]:
    if value is None or not value.strip():
        return CONSISTENCY_CHECK_TABLES
    return validate_market_tables(tuple(part.strip() for part in value.split(",") if part.strip()))


def format_consistency_report(report: ConsistencyReport) -> str:
    sample_dates = ",".join(trade_date.isoformat() for trade_date in report.sample_dates) or "none"
    lines = [
        (
            f"range={report.start_date.isoformat()}..{report.end_date.isoformat()} "
            f"tables={','.join(report.tables)} sample_dates={sample_dates}"
        )
    ]
    if report.gaps:
        lines.append("gaps:")
        for gap in report.gaps:
            statuses = " ".join(
                f"{table_name}={gap.status_for_table(table_name) or 'missing'}" for table_name in report.tables
            )
            lines.append(
                f"  {gap.trade_date.isoformat()} {statuses}"
            )

    lines.append("comparisons:")
    if not report.comparisons:
        lines.append("  none")
    for comparison in report.comparisons:
        suffix = f" reason={comparison.reason}" if comparison.reason else ""
        lines.append(
            f"  {comparison.table_name} {comparison.trade_date.isoformat()} "
            f"status={comparison.status} rows={comparison.row_count}{suffix}"
        )
    lines.append(f"result={'passed' if report.passed else 'failed'}")
    return "\n".join(lines)


def _market_gaps_for_tables(
    engine: Engine,
    start_date: date,
    end_date: date,
    tables: tuple[str, ...],
) -> list[MarketDayStatus]:
    if tables == MARKET_TABLES:
        return all_market_gaps(start_date=start_date, end_date=end_date, engine=engine)

    rows = market_day_status(start_date, end_date, engine=engine)
    return [row for row in rows if not _selected_tables_complete(row, tables)]


def _selected_tables_complete(row: MarketDayStatus, tables: tuple[str, ...]) -> bool:
    return all(
        row.status_for_table(table) == TaskStatus.SUCCESS
        for table in tables
        if row.trade_date >= MARKET_TABLE_START_DATES[table]
    )


def _complete_trade_dates(
    engine: Engine,
    start_date: date,
    end_date: date,
    tables: tuple[str, ...],
) -> list[date]:
    effective_start_date = max([start_date, *(MARKET_TABLE_START_DATES[table_name] for table_name in tables)])
    state_checks = "\n".join(
        f"""
        AND EXISTS (
            SELECT 1
            FROM sync_task_state AS {table_name}_state
            WHERE {table_name}_state.table_name = '{table_name}'
              AND {table_name}_state.trade_date = cal.cal_date
              AND {table_name}_state.status = '{TaskStatus.SUCCESS}'
        )
        """
        for table_name in tables
    )
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                f"""
                SELECT DISTINCT cal.cal_date
                FROM trade_cal AS cal
                WHERE cal.is_open = 1
                  AND cal.cal_date BETWEEN :start_date AND :end_date
                  {state_checks}
                ORDER BY cal.cal_date
                """
            ),
            {"start_date": effective_start_date, "end_date": end_date},
        ).scalars().all()
    return list(rows)


def _sample_dates(
    dates: list[date],
    *,
    fixed_sample_count: int,
    recent_random_size: int,
    history_random_size: int,
    recent_window: int,
    seed: int,
) -> list[date]:
    if not dates:
        return []

    indexes = _fixed_sample_indexes(len(dates), fixed_sample_count)
    selected = {dates[index] for index in indexes}

    rng = random.Random(seed)
    recent_dates = dates[-recent_window:] if recent_window > 0 else []
    selected.update(rng.sample(recent_dates, min(recent_random_size, len(recent_dates))))
    selected.update(rng.sample(dates, min(history_random_size, len(dates))))
    return sorted(selected)


def _fixed_sample_indexes(date_count: int, sample_count: int) -> list[int]:
    if sample_count <= 0:
        return []
    if sample_count == 1:
        return [date_count - 1]
    return sorted({round(index * (date_count - 1) / (sample_count - 1)) for index in range(sample_count)})


def _compare_market_day(
    engine: Engine,
    client: MarketDataClient,
    table_name: str,
    trade_date: date,
    *,
    ctx: SyncContext,
) -> ConsistencyComparison:
    dataset = MARKET_DATASETS[table_name]
    api_df = _fetch_api(client, dataset, trade_date, ctx=ctx)
    db_df = _fetch_db(engine, dataset, trade_date)
    if len(api_df) != len(db_df):
        return ConsistencyComparison(
            table_name=table_name,
            trade_date=trade_date,
            status="failed",
            row_count=len(db_df),
            reason=f"row_count api={len(api_df)} db={len(db_df)}",
        )

    api_rows = _rows_by_key(api_df, dataset.expected_columns, dataset.unique_keys)
    db_rows = _rows_by_key(db_df, dataset.expected_columns, dataset.unique_keys)
    if len(api_rows) != len(api_df) or len(db_rows) != len(db_df):
        return ConsistencyComparison(
            table_name=table_name,
            trade_date=trade_date,
            status="failed",
            row_count=len(db_df),
            reason="duplicate_key",
        )

    api_keys = set(api_rows)
    db_keys = set(db_rows)
    if api_keys != db_keys:
        missing_in_db = sorted(api_keys - db_keys)[:5]
        extra_in_db = sorted(db_keys - api_keys)[:5]
        return ConsistencyComparison(
            table_name=table_name,
            trade_date=trade_date,
            status="failed",
            row_count=len(db_df),
            reason=f"key_set missing_in_db={missing_in_db} extra_in_db={extra_in_db}",
        )

    for key in sorted(api_keys):
        api_row = api_rows[key]
        db_row = db_rows[key]
        for column in dataset.expected_columns:
            if not _values_equal(api_row[column], db_row[column]):
                return ConsistencyComparison(
                    table_name=table_name,
                    trade_date=trade_date,
                    status="failed",
                    row_count=len(db_df),
                    reason=f"value key={key} column={column} api={api_row[column]!r} db={db_row[column]!r}",
                )

    return ConsistencyComparison(table_name=table_name, trade_date=trade_date, status="ok", row_count=len(db_df))


def _fetch_api(client: MarketDataClient, dataset: MarketDataset, trade_date: date, *, ctx: SyncContext) -> pd.DataFrame:
    api_date = trade_date.strftime("%Y%m%d")
    if dataset.name == "index_daily":
        from stock_sync.sync.index_daily import select_index_codes

        codes = select_index_codes(start_date=trade_date, end_date=trade_date, ctx=ctx)
        frames: list[pd.DataFrame] = []
        for code in codes:
            raw = ctx.client.fetch_index_daily(ts_code=code, trade_date=api_date)
            if not raw.empty:
                frames.append(raw)
        combined = (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame(columns=dataset.expected_columns)
        )
        return normalize_frame(dataset.name, combined)
    return normalize_frame(dataset.name, client.fetch_market(dataset, api_date))


def _fetch_db(engine: Engine, dataset: MarketDataset, trade_date: date) -> pd.DataFrame:
    quoted_columns = ", ".join(f'"{column}"' for column in dataset.expected_columns)
    query = text(
        f"""
        SELECT {quoted_columns}
        FROM "{dataset.name}"
        WHERE trade_date = :trade_date
        ORDER BY ts_code
        """
    )
    with engine.connect() as conn:
        return pd.read_sql_query(query, conn, params={"trade_date": trade_date})


def _rows_by_key(
    df: pd.DataFrame,
    columns: tuple[str, ...],
    key_columns: tuple[str, ...],
) -> dict[tuple[Any, ...], dict[str, Any]]:
    rows: dict[tuple[Any, ...], dict[str, Any]] = {}
    for raw in df.loc[:, list(columns)].to_dict(orient="records"):
        row = {column: _normalize_cell(raw[column]) for column in columns}
        key = tuple(row[column] for column in key_columns)
        rows[key] = row
    return rows


def _normalize_cell(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    if hasattr(value, "date") and not isinstance(value, date):
        return value.date()
    return value


def _canonical(value: Any) -> Any:
    value = _normalize_cell(value)
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError):
        return str(value)


def _values_equal(left: Any, right: Any) -> bool:
    left_value = _canonical(left)
    right_value = _canonical(right)
    if isinstance(left_value, Decimal) and isinstance(right_value, Decimal):
        return abs(left_value - right_value) <= NUMERIC_COMPARISON_TOLERANCE
    return left_value == right_value
