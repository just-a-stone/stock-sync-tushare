from __future__ import annotations

from datetime import date

from sqlalchemy.engine import Engine

from stock_sync.config import Settings
from stock_sync.sync.consistency import _values_equal, check_consistency
from stock_sync.sync.context import SyncContext

from ._fakes import FakeMarketClient
from ._helpers import clean_market_day, insert_daily_row, prepare_trade_cal_day, set_task_state

CONSISTENCY_DATE = date(2024, 1, 10)


def test_check_consistency_compares_sample_rows(settings: Settings, engine: Engine) -> None:
    prepare_trade_cal_day(engine, CONSISTENCY_DATE, is_open=1)
    clean_market_day(engine, "daily", CONSISTENCY_DATE)
    insert_daily_row(engine, CONSISTENCY_DATE, close=10.5)
    set_task_state(engine, "daily", CONSISTENCY_DATE, "success")

    result = check_consistency(
        start_date=CONSISTENCY_DATE,
        end_date=CONSISTENCY_DATE,
        tables=("daily",),
        fixed_sample_count=1,
        recent_random_size=0,
        history_random_size=0,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.passed
    assert result.sample_dates == (CONSISTENCY_DATE,)
    assert result.comparisons[0].status == "ok"

    clean_market_day(engine, "daily", CONSISTENCY_DATE)
    insert_daily_row(engine, CONSISTENCY_DATE, close=10.6)
    set_task_state(engine, "daily", CONSISTENCY_DATE, "success")

    failed = check_consistency(
        start_date=CONSISTENCY_DATE,
        end_date=CONSISTENCY_DATE,
        tables=("daily",),
        fixed_sample_count=1,
        recent_random_size=0,
        history_random_size=0,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert not failed.passed
    assert failed.comparisons[0].status == "failed"
    assert "column=close" in str(failed.comparisons[0].reason)


def test_numeric_consistency_tolerates_float_repr_noise() -> None:
    assert _values_equal(1.7415910000000001, "1.741591")
    assert not _values_equal(1.7415911, "1.741591")
