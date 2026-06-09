from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from stock_sync.config import Settings, get_settings
from stock_sync.exceptions import ConfigurationError
from stock_sync.task_status import TaskStatus

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def create_db_engine(settings: Settings | None = None) -> Engine:
    settings = settings or get_settings()
    if not settings.database_url:
        raise ConfigurationError("DATABASE_URL is required")
    return create_engine(settings.database_url, future=True)


def load_schema_sql() -> str:
    template = SCHEMA_PATH.read_text(encoding="utf-8")
    status_values = ", ".join(f"'{status}'" for status in TaskStatus)
    return template.format(STATUS_VALUES=status_values)


def init_db(settings: Settings | None = None) -> None:
    engine = create_db_engine(settings)
    schema_sql = load_schema_sql()
    with engine.begin() as conn:
        conn.exec_driver_sql(schema_sql)
