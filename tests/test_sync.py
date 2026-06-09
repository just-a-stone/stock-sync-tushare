from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.sync.datasets import PeriodicDataset
from stock_sync.sync.context import SyncContext
from stock_sync.sync.market import (
    sync_adj_factor,
    sync_daily,
    sync_daily_basic,
    sync_dc_daily,
    sync_dc_index,
    sync_dc_member,
    sync_limit_cpt_list,
    sync_limit_list_d,
    sync_limit_list_ths,
    sync_margin_detail,
    sync_moneyflow,
    sync_moneyflow_cnt_ths,
    sync_moneyflow_dc,
    sync_moneyflow_ind_ths,
    sync_moneyflow_ths,
    sync_market_table,
    sync_stk_limit,
    sync_stock_st,
    sync_suspend_d,
    sync_ths_daily,
    sync_ths_member,
)
from stock_sync.sync.basic import refresh_index_basic, refresh_stock_basic, refresh_ths_index
from stock_sync.sync.index_daily import sync_index_daily
from stock_sync.sync.sector_member import select_dc_index_codes, select_ths_index_codes
from stock_sync.sync.periodic import recent_quarter_ends, sync_periodic_table
from stock_sync.tushare.fields import EXPECTED_COLUMNS

from ._helpers import clean_market_day, clear_table_day, clear_ths_index, prepare_trade_cal_day, seed_dc_index, seed_index_basic, seed_ths_index
from .conftest import INTEGRATION_NON_TRADING_DATE, INTEGRATION_TRADE_DATE, MONEYFLOW_TRADE_DATE


def test_init_db_creates_tables_and_hypertables(engine: Engine) -> None:
    with engine.connect() as conn:
        for table_name in (
            "stock_basic",
            "trade_cal",
            "daily",
            "adj_factor",
            "daily_basic",
            "stk_limit",
            "limit_list_d",
            "limit_list_ths",
            "limit_cpt_list",
            "suspend_d",
            "stock_st",
            "margin_detail",
            "ths_index",
            "ths_daily",
            "dc_index",
            "dc_daily",
            "ths_member",
            "dc_member",
            "moneyflow",
            "moneyflow_dc",
            "moneyflow_ths",
            "moneyflow_cnt_ths",
            "moneyflow_ind_ths",
            "index_basic",
            "index_daily",
            "top_list",
            "top_inst",
            "fina_indicator",
            "forecast",
            "express",
            "sync_run",
            "sync_task_state",
        ):
            assert conn.execute(text("SELECT to_regclass(:table_name)"), {"table_name": table_name}).scalar_one()

        hypertable_count = conn.execute(
            text(
                """
                SELECT count(*)
                FROM timescaledb_information.hypertables
                WHERE hypertable_name IN (
                    'daily',
                    'adj_factor',
                    'daily_basic',
                    'stk_limit',
                    'limit_list_d',
                    'limit_list_ths',
                    'limit_cpt_list',
                    'suspend_d',
                    'stock_st',
                    'margin_detail',
                    'ths_daily',
                    'dc_index',
                    'dc_daily',
                    'ths_member',
                    'dc_member',
                    'moneyflow',
                    'moneyflow_dc',
                    'moneyflow_ths',
                    'moneyflow_cnt_ths',
                    'moneyflow_ind_ths',
                    'index_daily',
                    'top_list',
                    'top_inst'
                )
                """
            )
        ).scalar_one()
        assert hypertable_count == 23

        suspend_d_unique_columns = conn.execute(
            text(
                """
                SELECT array_agg(a.attname ORDER BY key_columns.ordinality)
                FROM pg_constraint c
                JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS key_columns(attnum, ordinality)
                  ON TRUE
                JOIN pg_attribute a
                  ON a.attrelid = c.conrelid
                 AND a.attnum = key_columns.attnum
                WHERE c.conrelid = 'suspend_d'::regclass
                  AND c.contype = 'u'
                  AND c.conname = 'suspend_d_ts_code_trade_date_suspend_type_key'
                """
            )
        ).scalar_one()
        assert suspend_d_unique_columns == ["ts_code", "trade_date", "suspend_type"]


@pytest.mark.parametrize(
    ("table_name", "sync_func", "trade_date", "min_rows"),
    (
        ("daily", sync_daily, INTEGRATION_TRADE_DATE, 1000),
        ("adj_factor", sync_adj_factor, INTEGRATION_TRADE_DATE, 1000),
        ("daily_basic", sync_daily_basic, INTEGRATION_TRADE_DATE, 1000),
        ("stk_limit", sync_stk_limit, INTEGRATION_TRADE_DATE, 1000),
        ("limit_list_d", sync_limit_list_d, date(2025, 5, 30), 10),
        ("limit_list_ths", sync_limit_list_ths, date(2025, 5, 30), 100),
        ("limit_cpt_list", sync_limit_cpt_list, date(2025, 5, 30), 10),
        ("suspend_d", sync_suspend_d, INTEGRATION_TRADE_DATE, 1),
        ("stock_st", sync_stock_st, MONEYFLOW_TRADE_DATE, 1),
        ("margin_detail", sync_margin_detail, INTEGRATION_TRADE_DATE, 1000),
        ("ths_daily", sync_ths_daily, date(2026, 5, 20), 100),
        ("dc_index", sync_dc_index, date(2026, 5, 20), 100),
        ("dc_daily", sync_dc_daily, INTEGRATION_TRADE_DATE, 100),
        ("moneyflow", sync_moneyflow, INTEGRATION_TRADE_DATE, 1000),
        ("moneyflow_dc", sync_moneyflow_dc, INTEGRATION_TRADE_DATE, 1000),
        ("moneyflow_ths", sync_moneyflow_ths, MONEYFLOW_TRADE_DATE, 1000),
        ("moneyflow_cnt_ths", sync_moneyflow_cnt_ths, MONEYFLOW_TRADE_DATE, 100),
        ("moneyflow_ind_ths", sync_moneyflow_ind_ths, MONEYFLOW_TRADE_DATE, 10),
    ),
)
def test_sync_market_table_writes_real_data_and_keeps_success_state(
    table_name: str,
    sync_func,
    trade_date: date,
    min_rows: int,
    engine: Engine,
    ctx: SyncContext,
) -> None:
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, table_name, trade_date)

    result = sync_func(
        trade_date=trade_date,
        force=True,
        decompress=True,
        ctx=ctx,
    )

    assert result.status == "success"
    assert result.row_count > min_rows

    with engine.connect() as conn:
        row_count = conn.execute(
            text(f"SELECT count(*) FROM {table_name} WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        ).scalar_one()
        task_status = conn.execute(
            text(
                """
                SELECT status
                FROM sync_task_state
                WHERE table_name = :table_name
                  AND trade_date = :trade_date
                """
            ),
            {"table_name": table_name, "trade_date": trade_date},
        ).scalar_one()

    assert row_count == result.row_count
    assert task_status == "success"

    skipped = sync_func(
        trade_date=trade_date,
        force=False,
        ctx=ctx,
    )

    assert skipped.status == "skipped"
    with engine.connect() as conn:
        task_status_after_skip = conn.execute(
            text(
                """
                SELECT status
                FROM sync_task_state
                WHERE table_name = :table_name
                  AND trade_date = :trade_date
                """
            ),
            {"table_name": table_name, "trade_date": trade_date},
        ).scalar_one()
    assert task_status_after_skip == "success"


def test_sync_daily_skips_real_non_trading_day(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    prepare_trade_cal_day(engine, trade_date=INTEGRATION_NON_TRADING_DATE, is_open=0)
    clean_market_day(engine, "daily", trade_date=INTEGRATION_NON_TRADING_DATE)

    result = sync_daily(
        trade_date=INTEGRATION_NON_TRADING_DATE,
        force=True,
        ctx=ctx,
    )

    assert result.status == "skipped"
    assert result.row_count == 0


def test_refresh_stock_basic_writes_real_snapshot(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    result = refresh_stock_basic(ctx=ctx)

    assert result.table_name == "stock_basic"
    assert result.row_count > 1000

    with engine.connect() as conn:
        row_count = conn.execute(text("SELECT count(*) FROM stock_basic")).scalar_one()
        listed_count = conn.execute(
            text("SELECT count(*) FROM stock_basic WHERE list_status = 'L'")
        ).scalar_one()
        full_field_count = conn.execute(
            text(
                """
                SELECT count(*)
                FROM stock_basic
                WHERE fullname IS NOT NULL
                  AND enname IS NOT NULL
                  AND exchange IS NOT NULL
                  AND curr_type IS NOT NULL
                  AND is_hs IS NOT NULL
                """
            )
        ).scalar_one()
        delisted_with_delist_date_count = conn.execute(
            text(
                """
                SELECT count(*)
                FROM stock_basic
                WHERE list_status = 'D'
                  AND delist_date IS NOT NULL
                """
            )
        ).scalar_one()

    assert row_count == result.row_count
    assert listed_count > 1000
    assert full_field_count > 1000
    assert delisted_with_delist_date_count > 0


def test_refresh_index_basic_writes_real_snapshot(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    result = refresh_index_basic(ctx=ctx)

    assert result.table_name == "index_basic"
    assert result.row_count > 0

    with engine.connect() as conn:
        row_count = conn.execute(text("SELECT count(*) FROM index_basic")).scalar_one()
        unique_count = conn.execute(
            text("SELECT count(DISTINCT ts_code) FROM index_basic")
        ).scalar_one()

    assert row_count == result.row_count
    assert unique_count == row_count


def test_refresh_ths_index_writes_real_snapshot(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    result = refresh_ths_index(ctx=ctx)

    assert result.table_name == "ths_index"
    assert result.row_count > 100

    with engine.connect() as conn:
        row_count = conn.execute(text("SELECT count(*) FROM ths_index")).scalar_one()
        unique_count = conn.execute(
            text("SELECT count(DISTINCT ts_code) FROM ths_index")
        ).scalar_one()

    assert row_count == result.row_count
    assert unique_count == row_count


def test_sync_index_daily_writes_real_data_and_keeps_success_state(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    trade_date = INTEGRATION_TRADE_DATE
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, "index_daily", trade_date)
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
            for code in ctx.settings.index_daily_codes
        ],
    )

    result = sync_index_daily(
        trade_date=trade_date,
        force=True,
        decompress=True,
        ctx=ctx,
    )

    assert result.status == "success"
    assert result.row_count > 0

    with engine.connect() as conn:
        row_count = conn.execute(
            text("SELECT count(*) FROM index_daily WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        ).scalar_one()
        task_status = conn.execute(
            text(
                """
                SELECT status
                FROM sync_task_state
                WHERE table_name = 'index_daily'
                  AND trade_date = :trade_date
                """
            ),
            {"trade_date": trade_date},
        ).scalar_one()

    assert row_count == result.row_count
    assert task_status == "success"

    skipped = sync_index_daily(trade_date=trade_date, ctx=ctx)
    assert skipped.status == "skipped"


def test_sync_ths_member_writes_real_data(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    trade_date = date(2026, 5, 20)
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, "ths_member", trade_date)
    clear_ths_index(engine)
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

    result = sync_ths_member(trade_date=trade_date, force=True, decompress=True, ctx=ctx)

    assert result.status == "success"
    assert result.row_count > 0
    assert select_ths_index_codes(ctx) == ["885564.TI"]

    with engine.connect() as conn:
        row_count = conn.execute(
            text("SELECT count(*) FROM ths_member WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        ).scalar_one()
    assert row_count == result.row_count


def test_sync_dc_member_writes_real_data(
    engine: Engine,
    ctx: SyncContext,
) -> None:
    trade_date = date(2026, 5, 20)
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, "dc_member", trade_date)
    clear_table_day(engine, "dc_index", trade_date)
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

    result = sync_dc_member(trade_date=trade_date, force=True, decompress=True, ctx=ctx)

    assert result.status == "success"
    assert result.row_count > 0
    assert select_dc_index_codes(trade_date, ctx) == ["BK0481.DC"]

    with engine.connect() as conn:
        row_count = conn.execute(
            text("SELECT count(*) FROM dc_member WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        ).scalar_one()
    assert row_count == result.row_count


@pytest.mark.parametrize("table_name", ["top_list", "top_inst"])
def test_sync_top_list_family_writes_real_data(
    table_name: str,
    engine: Engine,
    ctx: SyncContext,
) -> None:
    trade_date = INTEGRATION_TRADE_DATE
    prepare_trade_cal_day(engine, trade_date, is_open=1)
    clean_market_day(engine, table_name, trade_date)

    result = sync_market_table(
        table_name,
        trade_date=trade_date,
        force=True,
        decompress=True,
        ctx=ctx,
    )

    assert result.status == "success"

    with engine.connect() as conn:
        row_count = conn.execute(
            text(f"SELECT count(*) FROM {table_name} WHERE trade_date = :trade_date"),
            {"trade_date": trade_date},
        ).scalar_one()
        task_status = conn.execute(
            text(
                """
                SELECT status FROM sync_task_state
                WHERE table_name = :table_name AND trade_date = :trade_date
                """
            ),
            {"table_name": table_name, "trade_date": trade_date},
        ).scalar_one()
    assert row_count == result.row_count
    assert task_status == "success"


@pytest.mark.parametrize(
    ("table_name", "period_end"),
    (
        ("fina_indicator", date(2024, 12, 31)),
        ("forecast", date(2024, 12, 31)),
        ("express", date(2024, 12, 31)),
    ),
)
def test_sync_periodic_writes_real_data_and_keeps_success_state(
    table_name: str,
    period_end: date,
    engine: Engine,
    ctx: SyncContext,
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(f"DELETE FROM {table_name} WHERE end_date = :end_date"),
            {"end_date": period_end},
        )
        conn.execute(
            text(
                """
                DELETE FROM sync_task_state
                WHERE table_name = :table_name AND trade_date = :period_end
                """
            ),
            {"table_name": table_name, "period_end": period_end},
        )

    result = sync_periodic_table(table_name, period_end, force=True, ctx=ctx)

    assert result.status == "success"
    assert result.row_count > 0

    with engine.connect() as conn:
        row_count = conn.execute(
            text(f"SELECT count(*) FROM {table_name} WHERE end_date = :end_date"),
            {"end_date": period_end},
        ).scalar_one()
        task_status = conn.execute(
            text(
                """
                SELECT status FROM sync_task_state
                WHERE table_name = :table_name AND trade_date = :period_end
                """
            ),
            {"table_name": table_name, "period_end": period_end},
        ).scalar_one()
    assert row_count == result.row_count
    assert task_status == "success"

    skipped = sync_periodic_table(table_name, period_end, force=False, ctx=ctx)
    assert skipped.status == "skipped"


def test_sync_fina_indicator_drops_rows_missing_ann_date(settings, engine: Engine) -> None:
    period_end = date(2025, 12, 31)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM fina_indicator WHERE end_date = :end_date"), {"end_date": period_end})
        conn.execute(
            text(
                """
                DELETE FROM sync_task_state
                WHERE table_name = 'fina_indicator' AND trade_date = :period_end
                """
            ),
            {"period_end": period_end},
        )

    rows = [
        _fina_indicator_row("000001.SZ", "20260420", "20251231"),
        _fina_indicator_row("000002.SZ", None, "20251231"),
    ]
    ctx = SyncContext(settings=settings, engine=engine, client=_PeriodicClient(rows))

    result = sync_periodic_table("fina_indicator", period_end, force=True, ctx=ctx)

    assert result.status == "success"
    assert result.row_count == 1

    with engine.connect() as conn:
        stored = conn.execute(
            text(
                """
                SELECT ts_code, ann_date, end_date, update_flag
                FROM fina_indicator
                WHERE end_date = :end_date
                """
            ),
            {"end_date": period_end},
        ).one()

    assert stored == ("000001.SZ", date(2026, 4, 20), period_end, "0")


def test_recent_quarter_ends_returns_n_ascending() -> None:
    quarters = recent_quarter_ends(4, reference=date(2025, 5, 26))
    assert quarters == [
        date(2024, 6, 30),
        date(2024, 9, 30),
        date(2024, 12, 31),
        date(2025, 3, 31),
    ]


def test_recent_quarter_ends_excludes_future_quarter() -> None:
    quarters = recent_quarter_ends(2, reference=date(2025, 3, 30))
    assert quarters == [date(2024, 9, 30), date(2024, 12, 31)]


class _PeriodicClient:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows

    def fetch_periodic(self, dataset: PeriodicDataset, period: str) -> pd.DataFrame:
        assert dataset.name == "fina_indicator"
        assert period == "20251231"
        return pd.DataFrame(self.rows, columns=EXPECTED_COLUMNS["fina_indicator"])


def _fina_indicator_row(ts_code: str, ann_date: str | None, end_date: str) -> dict[str, object]:
    row = dict.fromkeys(EXPECTED_COLUMNS["fina_indicator"])
    row.update(
        {
            "ts_code": ts_code,
            "ann_date": ann_date,
            "end_date": end_date,
            "eps": 1.23,
            "update_flag": None,
        }
    )
    return row
