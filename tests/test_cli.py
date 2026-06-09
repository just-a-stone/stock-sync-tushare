from __future__ import annotations

from typer.main import get_command

from stock_sync.cli.main import app
from stock_sync.sync.consistency import CONSISTENCY_CHECK_TABLES


KESTRA_DAILY_YML = "ops/kestra/stock_sync_daily.yml"
KESTRA_INITIAL_LOAD_YML = "ops/kestra/stock_sync_initial_load.yml"


def test_cli_registers_index_commands() -> None:
    command = get_command(app)
    registered = set(command.commands)
    assert {
        "refresh-index-basic",
        "refresh-ths-index",
        "sync-index-daily",
        "backfill-index-daily",
    } <= registered


def test_cli_registers_moneyflow_commands() -> None:
    command = get_command(app)
    registered = set(command.commands)
    assert {
        "sync-moneyflow",
        "sync-moneyflow-dc",
        "backfill-moneyflow",
        "backfill-moneyflow-dc",
    } <= registered


def test_cli_registers_tradability_commands() -> None:
    command = get_command(app)
    registered = set(command.commands)
    assert {
        "sync-stk-limit",
        "sync-limit-list-d",
        "sync-limit-list-ths",
        "sync-limit-cpt-list",
        "sync-suspend-d",
        "sync-stock-st",
        "sync-margin-detail",
        "backfill-stk-limit",
        "backfill-limit-list-d",
        "backfill-limit-list-ths",
        "backfill-limit-cpt-list",
        "backfill-suspend-d",
        "backfill-stock-st",
        "backfill-margin-detail",
    } <= registered


def test_cli_registers_sector_commands() -> None:
    command = get_command(app)
    registered = set(command.commands)
    assert {
        "sync-ths-daily",
        "sync-ths-member",
        "sync-dc-index",
        "sync-dc-daily",
        "sync-dc-member",
        "backfill-ths-daily",
        "backfill-ths-member",
        "backfill-dc-index",
        "backfill-dc-daily",
        "backfill-dc-member",
    } <= registered


def test_kestra_syncs_non_paused_local_tables() -> None:
    with open(KESTRA_DAILY_YML) as file:
        workflow = file.read()

    expected_sync_commands = {
        "backfill-daily",
        "backfill-adj-factor",
        "backfill-daily-basic",
        "backfill-index-daily",
        "backfill-ths-daily",
        "backfill-dc-index",
        "backfill-dc-daily",
        "backfill-stk-limit",
        "backfill-limit-list-d",
        "backfill-limit-cpt-list",
        "backfill-suspend-d",
        "backfill-stock-st",
        "backfill-margin-detail",
        "backfill-moneyflow",
        "backfill-moneyflow-dc",
        "backfill-moneyflow-ths",
        "backfill-top-list",
        "backfill-top-inst",
    }
    for command in expected_sync_commands:
        assert f":{command}" in workflow

    excluded_tables = {
        "limit_list_ths",
        "moneyflow_cnt_ths",
        "moneyflow_ind_ths",
        "ths_member",
        "dc_member",
    }
    sync_block = workflow.split("for TABLE_COMMAND in", 1)[1].split("  - id: sync_fundamentals", 1)[0]
    for table_name in excluded_tables:
        assert table_name not in sync_block

    assert "refresh-ths-index" in workflow
    assert "backfill-fundamentals-all" in workflow


def test_kestra_consistency_uses_supported_tables_only() -> None:
    with open(KESTRA_DAILY_YML) as file:
        workflow = file.read()

    expected_tables = {
        "daily",
        "adj_factor",
        "daily_basic",
        "index_daily",
        "ths_daily",
        "dc_index",
        "dc_daily",
        "stk_limit",
        "limit_list_d",
        "limit_cpt_list",
        "suspend_d",
        "stock_st",
        "margin_detail",
        "moneyflow",
        "moneyflow_dc",
        "moneyflow_ths",
    }
    consistency_block = workflow.split(".venv/bin/stock-sync check-consistency", 1)[1]
    for table_name in expected_tables:
        assert table_name in CONSISTENCY_CHECK_TABLES
        assert table_name in consistency_block

    for table_name in {"top_list", "top_inst", "limit_list_ths", "moneyflow_cnt_ths", "moneyflow_ind_ths"}:
        assert table_name not in consistency_block


def test_kestra_initial_load_covers_non_paused_local_tables() -> None:
    with open(KESTRA_INITIAL_LOAD_YML) as file:
        workflow = file.read()

    assert "id: stock_sync_initial_load" in workflow
    assert "triggers:" not in workflow
    assert ".venv/bin/stock-sync init-db" in workflow
    assert ".venv/bin/stock-sync refresh-ths-index" in workflow
    assert ".venv/bin/stock-sync backfill-fundamentals-all" in workflow

    expected_sync_commands = {
        "backfill-daily",
        "backfill-adj-factor",
        "backfill-daily-basic",
        "backfill-index-daily",
        "backfill-ths-daily",
        "backfill-dc-index",
        "backfill-dc-daily",
        "backfill-stk-limit",
        "backfill-limit-list-d",
        "backfill-limit-cpt-list",
        "backfill-suspend-d",
        "backfill-stock-st",
        "backfill-margin-detail",
        "backfill-moneyflow",
        "backfill-moneyflow-dc",
        "backfill-moneyflow-ths",
        "backfill-top-list",
        "backfill-top-inst",
    }
    for command in expected_sync_commands:
        assert f":{command}:" in workflow

    backfill_block = workflow.split("for TABLE_COMMAND in", 1)[1].split("  - id: backfill_fundamentals", 1)[0]
    for table_name in {"limit_list_ths", "moneyflow_cnt_ths", "moneyflow_ind_ths", "ths_member", "dc_member"}:
        assert table_name not in backfill_block
