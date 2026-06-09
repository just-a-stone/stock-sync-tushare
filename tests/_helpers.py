from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Engine


def prepare_trade_cal_day(engine: Engine, trade_date: date, *, is_open: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO trade_cal (exchange, cal_date, is_open, pretrade_date)
                VALUES ('SSE', :trade_date, :is_open, NULL)
                ON CONFLICT (exchange, cal_date)
                DO UPDATE SET is_open = EXCLUDED.is_open
                """
            ),
            {"trade_date": trade_date, "is_open": is_open},
        )


def clean_market_day(engine: Engine, table_name: str, trade_date: date) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(f"DELETE FROM {table_name} WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        )
        conn.execute(
            text(
                """
                DELETE FROM sync_task_state
                WHERE table_name = :table_name
                  AND trade_date = :trade_date
                """
            ),
            {"table_name": table_name, "trade_date": trade_date},
        )


def clear_table_day(engine: Engine, table_name: str, trade_date: date) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(f"DELETE FROM {table_name} WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        )


def clean_task_states(engine: Engine, *trade_dates: date) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM sync_task_state WHERE trade_date = ANY(:trade_dates)"),
            {"trade_dates": list(trade_dates)},
        )


def set_task_state(engine: Engine, table_name: str, trade_date: date, status: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO sync_task_state (
                    table_name,
                    trade_date,
                    status,
                    row_count,
                    attempt_count,
                    updated_at
                )
                VALUES (:table_name, :trade_date, :status, 1, 1, now())
                ON CONFLICT (table_name, trade_date)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    row_count = EXCLUDED.row_count,
                    attempt_count = sync_task_state.attempt_count + 1,
                    updated_at = now()
                """
            ),
            {"table_name": table_name, "trade_date": trade_date, "status": status},
        )


def insert_daily_row(engine: Engine, trade_date: date, *, close: float) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO daily (
                    ts_code,
                    trade_date,
                    open,
                    high,
                    low,
                    close,
                    pre_close,
                    change,
                    pct_chg,
                    vol,
                    amount
                )
                VALUES (
                    '000001.SZ',
                    :trade_date,
                    10,
                    11,
                    9,
                    :close,
                    10,
                    0.5,
                    5,
                    1000,
                    10000
                )
                """
            ),
            {"trade_date": trade_date, "close": close},
        )


def clear_index_basic(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM index_basic"))


def clear_ths_index(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM ths_index"))


def seed_ths_index(
    engine: Engine,
    rows: list[dict[str, object]],
) -> None:
    with engine.begin() as conn:
        for row in rows:
            conn.execute(
                text(
                    """
                    INSERT INTO ths_index (
                        ts_code,
                        name,
                        count,
                        exchange,
                        list_date,
                        type
                    )
                    VALUES (
                        :ts_code,
                        :name,
                        :count,
                        :exchange,
                        :list_date,
                        :type
                    )
                    ON CONFLICT (ts_code) DO UPDATE SET
                        name = EXCLUDED.name,
                        count = EXCLUDED.count,
                        exchange = EXCLUDED.exchange,
                        list_date = EXCLUDED.list_date,
                        type = EXCLUDED.type
                    """
                ),
                {
                    "ts_code": row["ts_code"],
                    "name": row.get("name"),
                    "count": row.get("count"),
                    "exchange": row.get("exchange"),
                    "list_date": row.get("list_date"),
                    "type": row.get("type"),
                },
            )


def seed_dc_index(
    engine: Engine,
    trade_date: date,
    rows: list[dict[str, object]],
) -> None:
    with engine.begin() as conn:
        for row in rows:
            conn.execute(
                text(
                    """
                    INSERT INTO dc_index (
                        ts_code,
                        trade_date,
                        name,
                        "leading",
                        leading_code,
                        pct_change,
                        leading_pct,
                        total_mv,
                        turnover_rate,
                        up_num,
                        down_num,
                        idx_type,
                        level
                    )
                    VALUES (
                        :ts_code,
                        :trade_date,
                        :name,
                        :leading,
                        :leading_code,
                        :pct_change,
                        :leading_pct,
                        :total_mv,
                        :turnover_rate,
                        :up_num,
                        :down_num,
                        :idx_type,
                        :level
                    )
                    ON CONFLICT (ts_code, trade_date) DO UPDATE SET
                        name = EXCLUDED.name,
                        "leading" = EXCLUDED."leading",
                        leading_code = EXCLUDED.leading_code
                    """
                ),
                {
                    "ts_code": row["ts_code"],
                    "trade_date": trade_date,
                    "name": row.get("name"),
                    "leading": row.get("leading"),
                    "leading_code": row.get("leading_code"),
                    "pct_change": row.get("pct_change"),
                    "leading_pct": row.get("leading_pct"),
                    "total_mv": row.get("total_mv"),
                    "turnover_rate": row.get("turnover_rate"),
                    "up_num": row.get("up_num"),
                    "down_num": row.get("down_num"),
                    "idx_type": row.get("idx_type"),
                    "level": row.get("level"),
                },
            )


def seed_index_basic(
    engine: Engine,
    rows: list[dict[str, object]],
) -> None:
    with engine.begin() as conn:
        for row in rows:
            conn.execute(
                text(
                    """
                    INSERT INTO index_basic (
                        ts_code,
                        name,
                        fullname,
                        market,
                        publisher,
                        index_type,
                        category,
                        base_date,
                        base_point,
                        list_date,
                        weight_rule,
                        "desc",
                        exp_date
                    )
                    VALUES (
                        :ts_code,
                        :name,
                        :fullname,
                        :market,
                        :publisher,
                        :index_type,
                        :category,
                        :base_date,
                        :base_point,
                        :list_date,
                        :weight_rule,
                        :desc,
                        :exp_date
                    )
                    ON CONFLICT (ts_code) DO UPDATE SET
                        list_date = EXCLUDED.list_date,
                        exp_date = EXCLUDED.exp_date,
                        market = EXCLUDED.market
                    """
                ),
                {
                    "ts_code": row["ts_code"],
                    "name": row.get("name"),
                    "fullname": row.get("fullname"),
                    "market": row.get("market"),
                    "publisher": row.get("publisher"),
                    "index_type": row.get("index_type"),
                    "category": row.get("category"),
                    "base_date": row.get("base_date"),
                    "base_point": row.get("base_point"),
                    "list_date": row.get("list_date"),
                    "weight_rule": row.get("weight_rule"),
                    "desc": row.get("desc"),
                    "exp_date": row.get("exp_date"),
                },
            )
