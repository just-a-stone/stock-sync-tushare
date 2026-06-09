from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection

from stock_sync.tushare.fields import EXPECTED_COLUMNS


def quote_ident(identifier: str) -> str:
    if not identifier.replace("_", "").isalnum():
        raise ValueError(f"invalid SQL identifier: {identifier!r}")
    return f'"{identifier}"'


def records_from_frame(df: pd.DataFrame, columns: Sequence[str]) -> list[dict[str, object]]:
    if df.empty:
        return []
    clean = df.loc[:, list(columns)].astype(object).where(pd.notna(df.loc[:, list(columns)]), None)
    return clean.to_dict(orient="records")


def bulk_insert(
    conn: Connection,
    table_name: str,
    df: pd.DataFrame,
    columns: Sequence[str] | None = None,
) -> int:
    columns = tuple(columns or EXPECTED_COLUMNS[table_name])
    records = records_from_frame(df, columns)
    if not records:
        return 0

    quoted_table = quote_ident(table_name)
    quoted_columns = ", ".join(quote_ident(column) for column in columns)
    values = ", ".join(f":{column}" for column in columns)
    conn.execute(text(f"INSERT INTO {quoted_table} ({quoted_columns}) VALUES ({values})"), records)
    return len(records)


def delete_for_trade_date(conn: Connection, table_name: str, trade_date: date) -> int:
    result = conn.execute(
        text(f"DELETE FROM {quote_ident(table_name)} WHERE trade_date = :trade_date"),
        {"trade_date": trade_date},
    )
    return int(result.rowcount or 0)


def delete_for_period(
    conn: Connection,
    table_name: str,
    period_column: str,
    period_end: date,
) -> int:
    result = conn.execute(
        text(
            f"DELETE FROM {quote_ident(table_name)} "
            f"WHERE {quote_ident(period_column)} = :period_end"
        ),
        {"period_end": period_end},
    )
    return int(result.rowcount or 0)


def replace_trade_date(
    conn: Connection,
    table_name: str,
    trade_date: date,
    df: pd.DataFrame,
    columns: Sequence[str] | None = None,
) -> int:
    delete_for_trade_date(conn, table_name, trade_date)
    return bulk_insert(conn, table_name, df, columns=columns)


def replace_period(
    conn: Connection,
    table_name: str,
    period_column: str,
    period_end: date,
    df: pd.DataFrame,
    columns: Sequence[str] | None = None,
) -> int:
    delete_for_period(conn, table_name, period_column, period_end)
    return bulk_insert(conn, table_name, df, columns=columns)


def truncate_and_insert(
    conn: Connection,
    table_name: str,
    df: pd.DataFrame,
    columns: Sequence[str] | None = None,
) -> int:
    if conn.dialect.name == "sqlite":
        conn.execute(text(f"DELETE FROM {quote_ident(table_name)}"))
    else:
        conn.execute(text(f"TRUNCATE TABLE {quote_ident(table_name)}"))
    return bulk_insert(conn, table_name, df, columns=columns)
