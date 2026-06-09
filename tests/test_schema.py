from __future__ import annotations

from stock_sync.db.schema import load_schema_sql
from stock_sync.task_status import TaskStatus


def test_load_schema_sql_substitutes_status_values() -> None:
    sql = load_schema_sql()
    assert "{STATUS_VALUES}" not in sql
    expected = ", ".join(f"'{status}'" for status in TaskStatus)
    assert expected in sql
    assert sql.count(f"CHECK (status IN ({expected}))") == 2


def test_load_schema_sql_covers_all_task_status_values() -> None:
    sql = load_schema_sql()
    for status in TaskStatus:
        assert f"'{status}'" in sql


def test_stock_basic_schema_includes_full_tushare_fields() -> None:
    sql = load_schema_sql()
    for column in (
        "fullname TEXT",
        "enname TEXT",
        "exchange TEXT",
        "curr_type TEXT",
        "delist_date DATE",
        "is_hs TEXT",
    ):
        assert column in sql

    for column in ("fullname", "enname", "exchange", "curr_type", "delist_date", "is_hs"):
        assert f"ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS {column}" in sql


def test_suspend_d_schema_keys_by_suspend_type() -> None:
    sql = load_schema_sql()

    assert "UNIQUE (ts_code, trade_date, suspend_type)" in sql
    assert "DROP CONSTRAINT IF EXISTS suspend_d_ts_code_trade_date_key" in sql
    assert "suspend_d_ts_code_trade_date_suspend_type_key" in sql


def test_limit_tables_schema_keys_by_event_type() -> None:
    sql = load_schema_sql()

    assert "CREATE TABLE IF NOT EXISTS limit_list_d" in sql
    assert 'UNIQUE (ts_code, trade_date, "limit")' in sql
    assert "CREATE TABLE IF NOT EXISTS limit_list_ths" in sql
    assert "UNIQUE (ts_code, trade_date, limit_type)" in sql
    assert "CREATE TABLE IF NOT EXISTS limit_cpt_list" in sql
    assert "UNIQUE (ts_code, trade_date)" in sql
