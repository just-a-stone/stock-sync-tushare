from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.config import Settings
from stock_sync.exceptions import CompressedChunkError
from stock_sync.sync.backfill import (
    BackfillError,
    backfill_all_market_tables,
    backfill_daily,
    backfill_limit_cpt_list,
    backfill_limit_list_d,
    backfill_limit_list_ths,
    backfill_margin_detail,
    backfill_moneyflow,
    backfill_moneyflow_cnt_ths,
    backfill_moneyflow_dc,
    backfill_moneyflow_ind_ths,
    backfill_moneyflow_ths,
    backfill_dc_daily,
    backfill_dc_index,
    backfill_dc_member,
    backfill_stk_limit,
    backfill_stock_st,
    backfill_ths_daily,
    backfill_ths_member,
)
from stock_sync.sync.context import SyncContext
from stock_sync.sync.status import MARKET_TABLES, MARKET_TABLE_START_DATES

from ._fakes import FakeMarketClient
from ._helpers import clean_market_day, clear_index_basic, prepare_trade_cal_day, seed_dc_index, seed_index_basic, seed_ths_index
from .conftest import INTEGRATION_TRADE_DATE, MONEYFLOW_TRADE_DATE

BACKFILL_SECOND_DATE = date(2024, 1, 3)
BACKFILL_THIRD_DATE = date(2024, 1, 4)
MONEYFLOW_THS_BEFORE_START_DATE = date(2024, 12, 18)
MONEYFLOW_THS_START_DATE = date(2024, 12, 19)
MONEYFLOW_CNT_IND_BEFORE_START_DATE = date(2024, 9, 9)
MONEYFLOW_CNT_IND_START_DATE = date(2024, 9, 10)
MONEYFLOW_DC_BEFORE_START_DATE = date(2023, 12, 29)
MONEYFLOW_DC_START_DATE = date(2024, 1, 2)
STK_LIMIT_BEFORE_START_DATE = date(2009, 12, 30)
STK_LIMIT_START_DATE = date(2009, 12, 31)
STOCK_ST_BEFORE_START_DATE = date(2024, 6, 28)
STOCK_ST_START_DATE = date(2024, 7, 1)
MARGIN_DETAIL_BEFORE_START_DATE = date(2010, 12, 31)
MARGIN_DETAIL_START_DATE = date(2011, 1, 4)
LIMIT_LIST_D_BEFORE_START_DATE = date(2019, 11, 27)
LIMIT_LIST_D_START_DATE = date(2019, 11, 28)
LIMIT_LIST_THS_BEFORE_START_DATE = date(2023, 10, 31)
LIMIT_LIST_THS_START_DATE = date(2023, 11, 1)
LIMIT_CPT_LIST_BEFORE_START_DATE = date(2023, 11, 10)
LIMIT_CPT_LIST_START_DATE = date(2023, 11, 13)
DC_SECTOR_BEFORE_START_DATE = date(2026, 5, 19)
DC_SECTOR_START_DATE = date(2026, 5, 20)


def test_backfill_daily_reuses_one_run_and_skips_success(
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, INTEGRATION_TRADE_DATE, is_open=1)
    prepare_trade_cal_day(engine, BACKFILL_SECOND_DATE, is_open=1)
    clean_market_day(engine, "daily", INTEGRATION_TRADE_DATE)
    clean_market_day(engine, "daily", BACKFILL_SECOND_DATE)

    result = backfill_daily(
        start_date=INTEGRATION_TRADE_DATE,
        end_date=BACKFILL_SECOND_DATE,
        force=True,
        decompress=True,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.table_name == "daily"
    assert result.total_dates == 2
    assert result.status_counts == {"success": 2}

    with engine.connect() as conn:
        run = conn.execute(
            text("SELECT command, mode, status FROM sync_run WHERE id = :run_id"),
            {"run_id": result.run_id},
        ).one()
        last_run_ids = conn.execute(
            text(
                """
                SELECT DISTINCT last_run_id
                FROM sync_task_state
                WHERE table_name = 'daily'
                  AND trade_date BETWEEN :start_date AND :end_date
                """
            ),
            {"start_date": INTEGRATION_TRADE_DATE, "end_date": BACKFILL_SECOND_DATE},
        ).scalars().all()

    assert run == ("backfill-daily", "backfill", "success")
    assert last_run_ids == [result.run_id]

    skipped = backfill_daily(
        start_date=INTEGRATION_TRADE_DATE,
        end_date=BACKFILL_SECOND_DATE,
        force=False,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert skipped.total_dates == 2
    assert skipped.status_counts == {"skipped": 2}


def test_backfill_daily_stops_on_waiting_data(
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, INTEGRATION_TRADE_DATE, is_open=1)
    prepare_trade_cal_day(engine, BACKFILL_SECOND_DATE, is_open=1)
    prepare_trade_cal_day(engine, BACKFILL_THIRD_DATE, is_open=1)
    for trade_date in (INTEGRATION_TRADE_DATE, BACKFILL_SECOND_DATE, BACKFILL_THIRD_DATE):
        clean_market_day(engine, "daily", trade_date)

    with pytest.raises(BackfillError, match="daily backfill stopped at 2024-01-03"):
        backfill_daily(
            start_date=INTEGRATION_TRADE_DATE,
            end_date=BACKFILL_THIRD_DATE,
            force=True,
            decompress=True,
            ctx=SyncContext(
                settings=settings,
                engine=engine,
                client=FakeMarketClient(empty_dates={"20240103"}),
            ),
        )

    with engine.connect() as conn:
        statuses = dict(
            conn.execute(
                text(
                    """
                    SELECT trade_date, status
                    FROM sync_task_state
                    WHERE table_name = 'daily'
                      AND trade_date BETWEEN :start_date AND :end_date
                    ORDER BY trade_date
                    """
                ),
                {"start_date": INTEGRATION_TRADE_DATE, "end_date": BACKFILL_THIRD_DATE},
            ).all()
        )

    assert statuses == {
        INTEGRATION_TRADE_DATE: "success",
        BACKFILL_SECOND_DATE: "waiting_data",
    }


def test_backfill_daily_requires_decompress_for_compressed_chunks(
    settings: Settings,
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_trade_cal_day(engine, INTEGRATION_TRADE_DATE, is_open=1)
    clean_market_day(engine, "daily", INTEGRATION_TRADE_DATE)

    def fake_ensure_rewrite_allowed(*args, allow_decompress: bool, **kwargs):
        if not allow_decompress:
            raise CompressedChunkError("target range includes compressed chunks")
        return []

    monkeypatch.setattr("stock_sync.sync.market.ensure_rewrite_allowed", fake_ensure_rewrite_allowed)

    with pytest.raises(BackfillError, match="target range includes compressed chunks"):
        backfill_daily(
            start_date=INTEGRATION_TRADE_DATE,
            end_date=INTEGRATION_TRADE_DATE,
            force=True,
            decompress=False,
            ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
        )

    result = backfill_daily(
        start_date=INTEGRATION_TRADE_DATE,
        end_date=INTEGRATION_TRADE_DATE,
        force=True,
        decompress=True,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.status_counts == {"success": 1}


@pytest.mark.parametrize(
    ("table_name", "backfill_func", "before_date", "start_date"),
    (
        ("stk_limit", backfill_stk_limit, STK_LIMIT_BEFORE_START_DATE, STK_LIMIT_START_DATE),
        ("limit_list_d", backfill_limit_list_d, LIMIT_LIST_D_BEFORE_START_DATE, LIMIT_LIST_D_START_DATE),
        (
            "limit_list_ths",
            backfill_limit_list_ths,
            LIMIT_LIST_THS_BEFORE_START_DATE,
            LIMIT_LIST_THS_START_DATE,
        ),
        (
            "limit_cpt_list",
            backfill_limit_cpt_list,
            LIMIT_CPT_LIST_BEFORE_START_DATE,
            LIMIT_CPT_LIST_START_DATE,
        ),
        ("stock_st", backfill_stock_st, STOCK_ST_BEFORE_START_DATE, STOCK_ST_START_DATE),
        ("margin_detail", backfill_margin_detail, MARGIN_DETAIL_BEFORE_START_DATE, MARGIN_DETAIL_START_DATE),
        ("moneyflow_ths", backfill_moneyflow_ths, MONEYFLOW_THS_BEFORE_START_DATE, MONEYFLOW_THS_START_DATE),
        (
            "moneyflow_dc",
            backfill_moneyflow_dc,
            MONEYFLOW_DC_BEFORE_START_DATE,
            MONEYFLOW_DC_START_DATE,
        ),
        (
            "moneyflow_cnt_ths",
            backfill_moneyflow_cnt_ths,
            MONEYFLOW_CNT_IND_BEFORE_START_DATE,
            MONEYFLOW_CNT_IND_START_DATE,
        ),
        (
            "moneyflow_ind_ths",
            backfill_moneyflow_ind_ths,
            MONEYFLOW_CNT_IND_BEFORE_START_DATE,
            MONEYFLOW_CNT_IND_START_DATE,
        ),
        ("dc_index", backfill_dc_index, DC_SECTOR_BEFORE_START_DATE, DC_SECTOR_START_DATE),
        ("dc_daily", backfill_dc_daily, DC_SECTOR_BEFORE_START_DATE, DC_SECTOR_START_DATE),
    ),
)
def test_backfill_moneyflow_uses_table_start_date(
    table_name: str,
    backfill_func,
    before_date: date,
    start_date: date,
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, before_date, is_open=1)
    prepare_trade_cal_day(engine, start_date, is_open=1)
    clean_market_day(engine, table_name, before_date)
    clean_market_day(engine, table_name, start_date)

    result = backfill_func(
        start_date=before_date,
        end_date=start_date,
        force=True,
        decompress=True,
        ctx=SyncContext(
            settings=settings,
            engine=engine,
            client=FakeMarketClient(empty_dates={before_date.strftime("%Y%m%d")}),
        ),
    )

    assert result.start_date == start_date
    assert result.end_date == start_date
    assert result.total_dates == 1
    assert result.status_counts == {"success": 1}


def test_backfill_ths_daily_uses_no_late_table_start_date(settings: Settings, engine: Engine) -> None:
    trade_date = INTEGRATION_TRADE_DATE
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, "ths_daily", trade_date)

    result = backfill_ths_daily(
        start_date=trade_date,
        end_date=trade_date,
        force=True,
        decompress=True,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.start_date == trade_date
    assert result.status_counts == {"success": 1}


@pytest.mark.parametrize(
    ("table_name", "backfill_func"),
    (
        ("ths_member", backfill_ths_member),
        ("dc_member", backfill_dc_member),
    ),
)
def test_backfill_sector_member_writes_data(
    table_name: str,
    backfill_func,
    settings: Settings,
    engine: Engine,
) -> None:
    trade_date = DC_SECTOR_START_DATE if table_name == "dc_member" else INTEGRATION_TRADE_DATE
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, table_name, trade_date)
    if table_name == "ths_member":
        seed_ths_index(
            engine,
            [
                {
                    "ts_code": "885564.TI",
                    "name": "THS Banking",
                    "count": 42,
                    "exchange": "A",
                    "list_date": None,
                    "type": "N",
                }
            ],
        )
    else:
        seed_dc_index(
            engine,
            trade_date,
            [
                {
                    "ts_code": "BK0481.DC",
                    "name": "Banking",
                    "leading": "Ping An Bank",
                    "leading_code": "000001.SZ",
                    "pct_change": 1.0,
                    "leading_pct": 2.0,
                    "total_mv": 1000000,
                    "turnover_rate": 1.2,
                    "up_num": 10,
                    "down_num": 5,
                    "idx_type": "BK",
                    "level": "2",
                }
            ],
        )

    result = backfill_func(
        start_date=trade_date,
        end_date=trade_date,
        force=True,
        decompress=True,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.status_counts == {"success": 1}


def test_backfill_all_market_tables_runs_every_dataset(settings: Settings, engine: Engine) -> None:
    trade_date = DC_SECTOR_START_DATE
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    for table_name in MARKET_TABLES:
        clean_market_day(engine, table_name, trade_date)

    clear_index_basic(engine)
    seed_index_basic(
        engine,
        [
            {
                "ts_code": code,
                "name": code,
                "market": "SSE",
                "list_date": None,
                "exp_date": None,
            }
            for code in settings.index_daily_codes
        ],
    )
    seed_ths_index(
        engine,
        [
            {
                "ts_code": "885564.TI",
                "name": "THS Banking",
                "count": 42,
                "exchange": "A",
                "list_date": None,
                "type": "N",
            }
        ],
    )
    seed_dc_index(
        engine,
        trade_date,
        [
            {
                "ts_code": "BK0481.DC",
                "name": "Banking",
                "leading": "Ping An Bank",
                "leading_code": "000001.SZ",
                "pct_change": 1.0,
                "leading_pct": 2.0,
                "total_mv": 1000000,
                "turnover_rate": 1.2,
                "up_num": 10,
                "down_num": 5,
                "idx_type": "BK",
                "level": "2",
            }
        ],
    )

    result = backfill_all_market_tables(
        start_date=trade_date,
        end_date=trade_date,
        force=True,
        decompress=True,
        ctx=SyncContext(settings=settings, engine=engine, client=FakeMarketClient()),
    )

    assert result.all_succeeded
    assert set(result.results) == set(MARKET_TABLES)
    for table_name, table_result in result.results.items():
        assert table_result.total_dates == 1, table_name
        assert table_result.status_counts == {"success": 1}, table_name

    with engine.connect() as conn:
        run_ids = conn.execute(
            text(
                """
                SELECT DISTINCT last_run_id
                FROM sync_task_state
                WHERE trade_date = :trade_date
                  AND table_name = ANY(:tables)
                """
            ),
            {"trade_date": trade_date, "tables": list(MARKET_TABLES)},
        ).scalars().all()
    assert len(run_ids) == len(MARKET_TABLES)


def test_market_table_start_dates_match_probe() -> None:
    assert MARKET_TABLE_START_DATES["stk_limit"] == STK_LIMIT_START_DATE
    assert MARKET_TABLE_START_DATES["limit_list_d"] == LIMIT_LIST_D_START_DATE
    assert MARKET_TABLE_START_DATES["limit_list_ths"] == LIMIT_LIST_THS_START_DATE
    assert MARKET_TABLE_START_DATES["limit_cpt_list"] == LIMIT_CPT_LIST_START_DATE
    assert MARKET_TABLE_START_DATES["suspend_d"] == date.min
    assert MARKET_TABLE_START_DATES["stock_st"] == STOCK_ST_START_DATE
    assert MARKET_TABLE_START_DATES["margin_detail"] == MARGIN_DETAIL_START_DATE
    assert MARKET_TABLE_START_DATES["moneyflow"] == date.min
    assert MARKET_TABLE_START_DATES["moneyflow_dc"] == MONEYFLOW_DC_START_DATE
    assert MARKET_TABLE_START_DATES["moneyflow_ths"] == MONEYFLOW_THS_START_DATE
    assert MARKET_TABLE_START_DATES["moneyflow_cnt_ths"] == MONEYFLOW_CNT_IND_START_DATE
    assert MARKET_TABLE_START_DATES["moneyflow_ind_ths"] == MONEYFLOW_CNT_IND_START_DATE
    assert MARKET_TABLE_START_DATES["ths_daily"] == date.min
    assert MARKET_TABLE_START_DATES["ths_member"] == date.min
    assert MARKET_TABLE_START_DATES["dc_index"] == DC_SECTOR_START_DATE
    assert MARKET_TABLE_START_DATES["dc_daily"] == DC_SECTOR_START_DATE
    assert MARKET_TABLE_START_DATES["dc_member"] == DC_SECTOR_START_DATE
