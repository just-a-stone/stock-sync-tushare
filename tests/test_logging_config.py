from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

from stock_sync.config import Settings
from stock_sync.logging_config import configure_logging


def test_configure_logging_writes_console_logs_to_stdout(capsys, tmp_path: Path) -> None:
    settings = Settings(
        tushare_token="",
        tushare_api_url="",
        database_url="",
        default_start_date=date(2000, 1, 1),
        trade_cal_start_date=date(1990, 1, 1),
        trade_cal_end_date=date(2035, 12, 31),
        request_sleep_seconds=0,
        max_retries=1,
        retry_wait_seconds=0,
        rate_limit_retry_wait_seconds=0,
        log_dir=tmp_path,
        log_retention_days=1,
        log_level="INFO",
        index_daily_codes=("000001.SH",),
    )

    configure_logging(settings)

    logging.getLogger("stock_sync.test").info("stdout_probe")

    captured = capsys.readouterr()
    assert "stdout_probe" in captured.out
    assert captured.err == ""
