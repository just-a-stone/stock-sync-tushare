from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.db.schema import create_db_engine
from stock_sync.task_status import TaskStatus


def start_sync_run(command: str, mode: str | None = None, engine: Engine | None = None) -> int:
    engine = engine or create_db_engine()
    with engine.begin() as conn:
        return int(
            conn.execute(
                text(
                    f"""
                    INSERT INTO sync_run (command, mode, status)
                    VALUES (:command, :mode, '{TaskStatus.RUNNING}')
                    RETURNING id
                    """
                ),
                {"command": command, "mode": mode},
            ).scalar_one()
        )


def finish_sync_run(
    run_id: int,
    status: TaskStatus,
    error_message: str | None = None,
    engine: Engine | None = None,
) -> None:
    engine = engine or create_db_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE sync_run
                SET status = :status,
                    error_message = :error_message,
                    finished_at = now()
                WHERE id = :run_id
                """
            ),
            {
                "run_id": run_id,
                "status": str(status),
                "error_message": _truncate_error(error_message),
            },
        )


def _truncate_error(error_message: str | None) -> str | None:
    if error_message is None:
        return None
    return error_message[:4000]
