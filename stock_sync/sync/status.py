from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.db.schema import create_db_engine
from stock_sync.sync.datasets import MARKET_DATASETS
from stock_sync.task_status import TaskStatus

MARKET_TABLES = tuple(MARKET_DATASETS)
MARKET_TABLE_START_DATES = {
    dataset.name: dataset.start_date for dataset in MARKET_DATASETS.values()
}


@dataclass
class MarketDayStatus:
    trade_date: date
    statuses: dict[str, str | None]

    @property
    def is_complete(self) -> bool:
        return all(
            self.status_for_table(table_name) == TaskStatus.SUCCESS
            for table_name in MARKET_TABLES
            if self.is_table_required(table_name)
        )

    def status_for_table(self, table_name: str) -> str | None:
        return self.statuses.get(table_name)

    def is_table_required(self, table_name: str) -> bool:
        return self.trade_date >= MARKET_TABLE_START_DATES[table_name]


@dataclass(frozen=True)
class TableGap:
    trade_date: date
    table_name: str
    status: str | None


def market_day_status(
    start_date: date,
    end_date: date,
    *,
    engine: Engine | None = None,
) -> list[MarketDayStatus]:
    engine = engine or create_db_engine()
    select_columns = ",\n                    ".join(
        f"{name}.status AS {name}_status" for name in MARKET_TABLES
    )
    join_clauses = "\n                ".join(
        f"LEFT JOIN sync_task_state AS {name}\n                  ON {name}.table_name = '{name}'\n                 AND {name}.trade_date = open_days.trade_date"
        for name in MARKET_TABLES
    )
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                f"""
                WITH open_days AS (
                    SELECT DISTINCT cal_date AS trade_date
                    FROM trade_cal
                    WHERE is_open = 1
                      AND cal_date BETWEEN :start_date AND :end_date
                )
                SELECT
                    open_days.trade_date,
                    {select_columns}
                FROM open_days
                {join_clauses}
                ORDER BY open_days.trade_date
                """
            ),
            {"start_date": start_date, "end_date": end_date},
        ).all()

    return [
        MarketDayStatus(
            trade_date=row.trade_date,
            statuses={name: getattr(row, f"{name}_status") for name in MARKET_TABLES},
        )
        for row in rows
    ]


def table_gaps(
    table_name: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    engine: Engine | None = None,
) -> list[TableGap]:
    if table_name not in MARKET_TABLES:
        raise ValueError(f"unknown market table: {table_name}")

    engine = engine or create_db_engine()
    date_filter = _date_filter(start_date, end_date)
    table_start_date = MARKET_TABLE_START_DATES[table_name]
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                f"""
                WITH open_days AS (
                    SELECT DISTINCT cal_date AS trade_date
                    FROM trade_cal
                    WHERE is_open = 1
                      AND cal_date >= :table_start_date
                    {date_filter.sql}
                )
                SELECT open_days.trade_date, state.status
                FROM open_days
                LEFT JOIN sync_task_state AS state
                  ON state.table_name = :table_name
                 AND state.trade_date = open_days.trade_date
                WHERE state.status IS DISTINCT FROM '{TaskStatus.SUCCESS}'
                ORDER BY open_days.trade_date
                """
            ),
            {"table_name": table_name, "table_start_date": table_start_date, **date_filter.params},
        ).all()

    return [TableGap(trade_date=row.trade_date, table_name=table_name, status=row.status) for row in rows]


def all_market_gaps(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    engine: Engine | None = None,
) -> list[MarketDayStatus]:
    start_date, end_date = _effective_range(start_date, end_date)
    return [row for row in market_day_status(start_date, end_date, engine=engine) if not row.is_complete]


def format_status_table(rows: list[MarketDayStatus]) -> str:
    headers = ("trade_date", *MARKET_TABLES, "complete")
    return _format_table(
        headers,
        [
            (
                row.trade_date.isoformat(),
                *(
                    _display_status(
                        row.status_for_table(table_name),
                        required=row.is_table_required(table_name),
                    )
                    for table_name in MARKET_TABLES
                ),
                "yes" if row.is_complete else "no",
            )
            for row in rows
        ],
    )


def format_table_gaps(rows: list[TableGap]) -> str:
    return _format_table(
        ("trade_date", "table", "status"),
        [(row.trade_date.isoformat(), row.table_name, _display_status(row.status)) for row in rows],
    )


def _display_status(status: str | None, *, required: bool = True) -> str:
    if not required:
        return "n/a"
    return status or "missing"


@dataclass(frozen=True)
class _DateFilter:
    sql: str
    params: dict[str, date]


def _date_filter(start_date: date | None, end_date: date | None) -> _DateFilter:
    clauses = []
    params: dict[str, date] = {}
    if start_date is not None:
        clauses.append("AND cal_date >= :start_date")
        params["start_date"] = start_date
    if end_date is not None:
        clauses.append("AND cal_date <= :end_date")
        params["end_date"] = end_date
    return _DateFilter(sql="\n                    ".join(clauses), params=params)


def _effective_range(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    return start_date or date.min, end_date or date.max


def _format_table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        widths = [max(width, len(value)) for width, value in zip(widths, row)]

    def format_row(row: tuple[str, ...]) -> str:
        return "  ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip()

    separator = "  ".join("-" * width for width in widths)
    lines = [format_row(headers), separator]
    lines.extend(format_row(row) for row in rows)
    return "\n".join(lines)
