from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.engine import Engine

from stock_sync.db.state import latest_checkable_trade_date
from stock_sync.sync.status import MARKET_TABLES, all_market_gaps, market_day_status, table_gaps

from ._helpers import clean_task_states, prepare_trade_cal_day, set_task_state

STATUS_COMPLETE_DATE = date(2024, 1, 8)
STATUS_INCOMPLETE_DATE = date(2024, 1, 9)


def test_market_day_status_reports_completeness(engine: Engine) -> None:
    prepare_trade_cal_day(engine, STATUS_COMPLETE_DATE, is_open=1)
    prepare_trade_cal_day(engine, STATUS_INCOMPLETE_DATE, is_open=1)
    clean_task_states(engine, STATUS_COMPLETE_DATE, STATUS_INCOMPLETE_DATE)
    for table_name in MARKET_TABLES:
        set_task_state(engine, table_name, STATUS_COMPLETE_DATE, "success")
    set_task_state(engine, "daily", STATUS_INCOMPLETE_DATE, "success")
    set_task_state(engine, "adj_factor", STATUS_INCOMPLETE_DATE, "failed")

    rows = market_day_status(STATUS_COMPLETE_DATE, STATUS_INCOMPLETE_DATE, engine=engine)

    assert len(rows) == 2
    assert rows[0].trade_date == STATUS_COMPLETE_DATE
    assert rows[0].is_complete
    assert rows[1].trade_date == STATUS_INCOMPLETE_DATE
    assert not rows[1].is_complete
    assert rows[1].status_for_table("daily") == "success"
    assert rows[1].status_for_table("adj_factor") == "failed"
    assert rows[1].status_for_table("daily_basic") is None


def test_gaps_report_single_table_and_all_market_tables(engine: Engine) -> None:
    prepare_trade_cal_day(engine, STATUS_COMPLETE_DATE, is_open=1)
    prepare_trade_cal_day(engine, STATUS_INCOMPLETE_DATE, is_open=1)
    clean_task_states(engine, STATUS_COMPLETE_DATE, STATUS_INCOMPLETE_DATE)
    for table_name in MARKET_TABLES:
        set_task_state(engine, table_name, STATUS_COMPLETE_DATE, "success")
    set_task_state(engine, "daily", STATUS_INCOMPLETE_DATE, "success")
    set_task_state(engine, "adj_factor", STATUS_INCOMPLETE_DATE, "waiting_data")

    daily_gaps = table_gaps(
        "daily",
        start_date=STATUS_COMPLETE_DATE,
        end_date=STATUS_INCOMPLETE_DATE,
        engine=engine,
    )
    adj_factor_gaps = table_gaps(
        "adj_factor",
        start_date=STATUS_COMPLETE_DATE,
        end_date=STATUS_INCOMPLETE_DATE,
        engine=engine,
    )
    daily_basic_gaps = table_gaps(
        "daily_basic",
        start_date=STATUS_COMPLETE_DATE,
        end_date=STATUS_INCOMPLETE_DATE,
        engine=engine,
    )
    all_gaps = all_market_gaps(
        start_date=STATUS_COMPLETE_DATE,
        end_date=STATUS_INCOMPLETE_DATE,
        engine=engine,
    )

    assert daily_gaps == []
    assert [(row.trade_date, row.status) for row in adj_factor_gaps] == [
        (STATUS_INCOMPLETE_DATE, "waiting_data")
    ]
    assert [(row.trade_date, row.status) for row in daily_basic_gaps] == [
        (STATUS_INCOMPLETE_DATE, None)
    ]
    assert [row.trade_date for row in all_gaps] == [STATUS_INCOMPLETE_DATE]


def test_latest_checkable_trade_date_skips_today_before_cutoff(engine: Engine) -> None:
    prepare_trade_cal_day(engine, STATUS_COMPLETE_DATE, is_open=1)
    prepare_trade_cal_day(engine, STATUS_INCOMPLETE_DATE, is_open=1)

    before_cutoff = latest_checkable_trade_date(now=datetime(2024, 1, 9, 15, 59), engine=engine)
    at_cutoff = latest_checkable_trade_date(now=datetime(2024, 1, 9, 16, 0), engine=engine)

    assert before_cutoff == STATUS_COMPLETE_DATE
    assert at_cutoff == STATUS_INCOMPLETE_DATE
