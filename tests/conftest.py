from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

os.environ.setdefault("STOCK_SYNC_ENV_FILE", str(Path(__file__).resolve().parents[1] / ".env.test"))

from stock_sync.config import Settings, get_settings
from stock_sync.db.schema import init_db
from stock_sync.sync.context import SyncContext
from stock_sync.tushare import TushareClient

INTEGRATION_TRADE_DATE = date(2024, 1, 2)
INTEGRATION_NON_TRADING_DATE = date(2024, 1, 6)
MONEYFLOW_TRADE_DATE = date(2025, 1, 2)


@pytest.fixture(scope="session")
def settings() -> Settings:
    get_settings.cache_clear()
    loaded = get_settings()
    _assert_required_settings(loaded)
    _assert_safe_test_database(loaded.database_url)
    return loaded


@pytest.fixture(scope="session")
def client(settings: Settings) -> TushareClient:
    return TushareClient(settings=settings)


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    init_db(settings)
    created = create_engine(settings.database_url, future=True)
    try:
        yield created
    finally:
        created.dispose()


@pytest.fixture(scope="session")
def ctx(settings: Settings, engine: Engine, client: TushareClient) -> SyncContext:
    return SyncContext(settings=settings, engine=engine, client=client)


def database_name(database_url: str) -> str:
    return urlparse(database_url).path.rsplit("/", 1)[-1]


def _assert_required_settings(settings: Settings) -> None:
    missing = []
    if not settings.tushare_token:
        missing.append("TUSHARE_TOKEN")
    if not settings.tushare_api_url:
        missing.append("TUSHARE_API_URL")
    if not settings.database_url:
        missing.append("DATABASE_URL")
    if missing:
        pytest.fail(f".env.test is missing required settings: {', '.join(missing)}")


def _assert_safe_test_database(database_url: str) -> None:
    db_name = database_name(database_url)
    safe_markers = ("test", "dev", "local")
    if not any(marker in db_name.lower() for marker in safe_markers):
        pytest.fail(
            "Integration tests refuse to run unless DATABASE_URL points to a safe test database "
            f"(database name must contain one of {safe_markers}, got {db_name!r})."
        )
