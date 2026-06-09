from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from stock_sync.config import Settings
from stock_sync.exceptions import StockSyncError
from stock_sync.sync.backfill import BackfillError
from stock_sync.sync.context import SyncContext
from stock_sync.sync.index_daily import backfill_index_daily, select_index_codes, sync_index_daily

from ._fakes import FakeMarketClient
from ._helpers import clean_market_day, clear_index_basic, prepare_trade_cal_day, seed_index_basic

INDEX_TRADE_DATE = date(2024, 1, 2)
INDEX_NEXT_DATE = date(2024, 1, 3)


def _seed_codes(engine: Engine, codes: list[str], **overrides: object) -> None:
    seed_index_basic(
        engine,
        [
            {
                "ts_code": code,
                "name": code,
                "market": "SSE",
                "list_date": overrides.get("list_date"),
                "exp_date": overrides.get("exp_date"),
            }
            for code in codes
        ],
    )


def test_select_index_codes_respects_list_date(
    settings: Settings,
    engine: Engine,
) -> None:
    clear_index_basic(engine)
    seed_index_basic(
        engine,
        [
            {
                "ts_code": "AAA.SH",
                "name": "AAA",
                "market": "SSE",
                "list_date": date(2024, 1, 2),
                "exp_date": None,
            },
            {
                "ts_code": "BBB.SH",
                "name": "BBB",
                "market": "SSE",
                "list_date": date(2024, 1, 3),
                "exp_date": None,
            },
        ],
    )
    fake_settings = type(settings)(
        **{**settings.__dict__, "index_daily_codes": ("AAA.SH", "BBB.SH")}
    )
    ctx = SyncContext(settings=fake_settings, engine=engine, client=FakeMarketClient())

    codes = select_index_codes(start_date=INDEX_TRADE_DATE, end_date=INDEX_TRADE_DATE, ctx=ctx)
    assert codes == ["AAA.SH"]


def test_select_index_codes_respects_exp_date(
    settings: Settings,
    engine: Engine,
) -> None:
    clear_index_basic(engine)
    seed_index_basic(
        engine,
        [
            {
                "ts_code": "EXP.SH",
                "name": "EXP",
                "market": "SSE",
                "list_date": date(2020, 1, 1),
                "exp_date": date(2023, 12, 31),
            }
        ],
    )
    fake_settings = type(settings)(**{**settings.__dict__, "index_daily_codes": ("EXP.SH",)})
    ctx = SyncContext(settings=fake_settings, engine=engine, client=FakeMarketClient())

    with pytest.raises(StockSyncError, match="no eligible index codes"):
        select_index_codes(start_date=INDEX_TRADE_DATE, end_date=INDEX_TRADE_DATE, ctx=ctx)


def test_backfill_index_daily_uses_range_fetch(
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, INDEX_TRADE_DATE, is_open=1)
    prepare_trade_cal_day(engine, INDEX_NEXT_DATE, is_open=1)
    clean_market_day(engine, "index_daily", INDEX_TRADE_DATE)
    clean_market_day(engine, "index_daily", INDEX_NEXT_DATE)
    clear_index_basic(engine)
    _seed_codes(engine, ["IDX1.SH", "IDX2.SH"])

    fake_settings = type(settings)(
        **{**settings.__dict__, "index_daily_codes": ("IDX1.SH", "IDX2.SH")}
    )
    client = FakeMarketClient(
        index_daily_rows=[
            {
                "ts_code": "IDX1.SH",
                "trade_date": INDEX_TRADE_DATE.strftime("%Y%m%d"),
                "open": 3000,
                "high": 3100,
                "low": 2900,
                "close": 3050,
                "pre_close": 3000,
                "change": 50,
                "pct_chg": 1.67,
                "vol": 100,
                "amount": 1000,
            },
            {
                "ts_code": "IDX1.SH",
                "trade_date": INDEX_NEXT_DATE.strftime("%Y%m%d"),
                "open": 3050,
                "high": 3150,
                "low": 2950,
                "close": 3100,
                "pre_close": 3050,
                "change": 50,
                "pct_chg": 1.64,
                "vol": 100,
                "amount": 1000,
            },
            {
                "ts_code": "IDX2.SH",
                "trade_date": INDEX_TRADE_DATE.strftime("%Y%m%d"),
                "open": 2000,
                "high": 2100,
                "low": 1900,
                "close": 2050,
                "pre_close": 2000,
                "change": 50,
                "pct_chg": 2.5,
                "vol": 200,
                "amount": 2000,
            },
            {
                "ts_code": "IDX2.SH",
                "trade_date": INDEX_NEXT_DATE.strftime("%Y%m%d"),
                "open": 2050,
                "high": 2150,
                "low": 1950,
                "close": 2100,
                "pre_close": 2050,
                "change": 50,
                "pct_chg": 2.44,
                "vol": 200,
                "amount": 2000,
            },
        ],
    )
    ctx = SyncContext(settings=fake_settings, engine=engine, client=client)

    result = backfill_index_daily(
        start_date=INDEX_TRADE_DATE,
        end_date=INDEX_NEXT_DATE,
        force=True,
        decompress=True,
        ctx=ctx,
    )

    assert result.total_dates == 2
    assert result.status_counts == {"success": 2}

    # Verify range-fetch API contract: one call per code with the requested start/end.
    assert client.index_daily_range_calls == [
        {
            "ts_code": "IDX1.SH",
            "start_date": INDEX_TRADE_DATE.strftime("%Y%m%d"),
            "end_date": INDEX_NEXT_DATE.strftime("%Y%m%d"),
        },
        {
            "ts_code": "IDX2.SH",
            "start_date": INDEX_TRADE_DATE.strftime("%Y%m%d"),
            "end_date": INDEX_NEXT_DATE.strftime("%Y%m%d"),
        },
    ]

    with engine.connect() as conn:
        row_count = conn.execute(
            text(
                """
                SELECT count(*)
                FROM index_daily
                WHERE trade_date BETWEEN :start AND :end
                """
            ),
            {"start": INDEX_TRADE_DATE, "end": INDEX_NEXT_DATE},
        ).scalar_one()
    assert row_count == 4


def test_backfill_index_daily_stops_on_waiting_data(
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, INDEX_TRADE_DATE, is_open=1)
    prepare_trade_cal_day(engine, INDEX_NEXT_DATE, is_open=1)
    clean_market_day(engine, "index_daily", INDEX_TRADE_DATE)
    clean_market_day(engine, "index_daily", INDEX_NEXT_DATE)
    clear_index_basic(engine)
    _seed_codes(engine, ["WAIT.SH"])

    fake_settings = type(settings)(
        **{**settings.__dict__, "index_daily_codes": ("WAIT.SH",)}
    )
    client = FakeMarketClient(
        index_daily_rows=[
            {
                "ts_code": "WAIT.SH",
                "trade_date": INDEX_TRADE_DATE.strftime("%Y%m%d"),
                "open": 100,
                "high": 110,
                "low": 90,
                "close": 105,
                "pre_close": 100,
                "change": 5,
                "pct_chg": 5.0,
                "vol": 10,
                "amount": 1050,
            }
        ],
    )
    ctx = SyncContext(settings=fake_settings, engine=engine, client=client)

    with pytest.raises(BackfillError, match="index_daily backfill stopped at 2024-01-03"):
        backfill_index_daily(
            start_date=INDEX_TRADE_DATE,
            end_date=INDEX_NEXT_DATE,
            force=True,
            decompress=True,
            ctx=ctx,
        )

    with engine.connect() as conn:
        statuses = dict(
            conn.execute(
                text(
                    """
                    SELECT trade_date, status
                    FROM sync_task_state
                    WHERE table_name = 'index_daily'
                      AND trade_date BETWEEN :start AND :end
                    ORDER BY trade_date
                    """
                ),
                {"start": INDEX_TRADE_DATE, "end": INDEX_NEXT_DATE},
            ).all()
        )

    assert statuses == {
        INDEX_TRADE_DATE: "success",
        INDEX_NEXT_DATE: "waiting_data",
    }


def test_sync_index_daily_skips_when_already_success(
    settings: Settings,
    engine: Engine,
) -> None:
    prepare_trade_cal_day(engine, INDEX_TRADE_DATE, is_open=1)
    clean_market_day(engine, "index_daily", INDEX_TRADE_DATE)
    clear_index_basic(engine)
    _seed_codes(engine, ["IDXS.SH"])

    fake_settings = type(settings)(
        **{**settings.__dict__, "index_daily_codes": ("IDXS.SH",)}
    )
    ctx = SyncContext(
        settings=fake_settings,
        engine=engine,
        client=FakeMarketClient(),
    )

    result = sync_index_daily(trade_date=INDEX_TRADE_DATE, force=True, decompress=True, ctx=ctx)
    assert result.status == "success"

    skipped = sync_index_daily(trade_date=INDEX_TRADE_DATE, ctx=ctx)
    assert skipped.status == "skipped"
