from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from stock_sync.db.schema import create_db_engine
from stock_sync.task_status import TaskStatus

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def get_task_status(
    conn: Connection,
    table_name: str,
    trade_date: date,
) -> str | None:
    return conn.execute(
        text(
            """
            SELECT status
            FROM sync_task_state
            WHERE table_name = :table_name
              AND trade_date = :trade_date
            """
        ),
        {"table_name": table_name, "trade_date": trade_date},
    ).scalar_one_or_none()


def reset_running_tasks(table_name: str, engine: Engine | None = None) -> int:
    engine = engine or create_db_engine()
    with engine.begin() as conn:
        result = conn.execute(
            text(
                f"""
                UPDATE sync_task_state
                SET status = '{TaskStatus.FAILED}',
                    finished_at = now(),
                    error_message = 'Reset from stale running state at task start',
                    updated_at = now()
                WHERE table_name = :table_name
                  AND status = '{TaskStatus.RUNNING}'
                """
            ),
            {"table_name": table_name},
        )
        return int(result.rowcount or 0)


def trade_cal_has_rows(engine: Engine | None = None) -> bool:
    engine = engine or create_db_engine()
    with engine.connect() as conn:
        value = conn.execute(text("SELECT 1 FROM trade_cal LIMIT 1")).scalar_one_or_none()
    return value is not None


def open_trade_dates_between(
    start_date: date,
    end_date: date,
    engine: Engine | None = None,
) -> list[date]:
    engine = engine or create_db_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT DISTINCT cal_date
                FROM trade_cal
                WHERE is_open = 1
                  AND cal_date BETWEEN :start_date AND :end_date
                ORDER BY cal_date
                """
            ),
            {"start_date": start_date, "end_date": end_date},
        ).scalars()
        return list(rows)


def mark_task_running(
    conn: Connection,
    table_name: str,
    trade_date: date,
    run_id: int,
) -> None:
    conn.execute(
        text(
            f"""
            INSERT INTO sync_task_state (
                table_name,
                trade_date,
                status,
                row_count,
                attempt_count,
                last_run_id,
                started_at,
                finished_at,
                error_message,
                updated_at
            )
            VALUES (
                :table_name,
                :trade_date,
                '{TaskStatus.RUNNING}',
                NULL,
                1,
                :run_id,
                now(),
                NULL,
                NULL,
                now()
            )
            ON CONFLICT (table_name, trade_date)
            DO UPDATE SET
                status = '{TaskStatus.RUNNING}',
                row_count = NULL,
                attempt_count = sync_task_state.attempt_count + 1,
                last_run_id = EXCLUDED.last_run_id,
                started_at = now(),
                finished_at = NULL,
                error_message = NULL,
                updated_at = now()
            """
        ),
        {"table_name": table_name, "trade_date": trade_date, "run_id": run_id},
    )


def mark_task_finished(
    conn: Connection,
    table_name: str,
    trade_date: date,
    status: TaskStatus,
    row_count: int | None = None,
    error_message: str | None = None,
) -> None:
    conn.execute(
        text(
            """
            UPDATE sync_task_state
            SET status = :status,
                row_count = :row_count,
                finished_at = now(),
                error_message = :error_message,
                updated_at = now()
            WHERE table_name = :table_name
              AND trade_date = :trade_date
            """
        ),
        {
            "table_name": table_name,
            "trade_date": trade_date,
            "status": str(status),
            "row_count": row_count,
            "error_message": _truncate_error(error_message),
        },
    )


def latest_open_trade_date(engine: Engine | None = None) -> date:
    engine = engine or create_db_engine()
    with engine.connect() as conn:
        value = conn.execute(
            text(
                """
                SELECT max(cal_date)
                FROM trade_cal
                WHERE is_open = 1
                  AND cal_date <= current_date
                """
            )
        ).scalar_one_or_none()
    if value is None:
        raise ValueError("trade_cal has no open trading day not later than current_date")
    return value


def latest_checkable_trade_date(
    *,
    now: datetime | None = None,
    cutoff_time: time = time(16, 0),
    engine: Engine | None = None,
) -> date:
    if now is None:
        now = datetime.now(SHANGHAI_TZ)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=SHANGHAI_TZ)
    else:
        now = now.astimezone(SHANGHAI_TZ)
    as_of_date = now.date()
    operator = "<" if now.time() < cutoff_time else "<="

    engine = engine or create_db_engine()
    with engine.connect() as conn:
        value = conn.execute(
            text(
                f"""
                SELECT max(cal_date)
                FROM trade_cal
                WHERE is_open = 1
                  AND cal_date {operator} :as_of_date
                """
            ),
            {"as_of_date": as_of_date},
        ).scalar_one_or_none()
    if value is None:
        raise ValueError("trade_cal has no checkable open trading day")
    return value


def is_open_trade_date(conn: Connection, trade_date: date) -> bool:
    value = conn.execute(
        text(
            """
            SELECT is_open
            FROM trade_cal
            WHERE cal_date = :trade_date
            ORDER BY exchange
            LIMIT 1
            """
        ),
        {"trade_date": trade_date},
    ).scalar_one_or_none()
    return value == 1


def _truncate_error(error_message: str | None) -> str | None:
    if error_message is None:
        return None
    return error_message[:4000]
