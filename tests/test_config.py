from __future__ import annotations

import os
from pathlib import Path

from stock_sync.config import Settings

from .conftest import database_name

SAFE_DATABASE_MARKERS = ("test", "dev", "local")


def test_pytest_uses_env_test(settings: Settings) -> None:
    env_file = os.environ.get("STOCK_SYNC_ENV_FILE")

    assert env_file is not None
    assert Path(env_file).name == ".env.test"
    assert settings.tushare_token
    assert settings.tushare_api_url.startswith(("http://", "https://"))
    db_name = database_name(settings.database_url).lower()
    assert any(marker in db_name for marker in SAFE_DATABASE_MARKERS)


def test_settings_exposes_index_daily_codes(settings: Settings) -> None:
    assert isinstance(settings.index_daily_codes, tuple)
    assert len(settings.index_daily_codes) > 0
    assert all(isinstance(code, str) and code for code in settings.index_daily_codes)


def test_settings_exposes_rate_limit_retry_wait(settings: Settings) -> None:
    assert settings.rate_limit_retry_wait_seconds >= settings.retry_wait_seconds
