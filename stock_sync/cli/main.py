from __future__ import annotations

import logging
from datetime import date
from typing import Annotated

import typer

from stock_sync import __version__
from stock_sync.config import get_settings
from stock_sync.db.schema import init_db as run_init_db
from stock_sync.db.state import latest_checkable_trade_date, latest_open_trade_date
from stock_sync.exceptions import StockSyncError
from stock_sync.logging_config import configure_logging
from stock_sync.sync.backfill import AllBackfillResult, BackfillResult, backfill_all_market_tables, backfill_market_table
from stock_sync.sync.basic import refresh_index_basic as run_refresh_index_basic
from stock_sync.sync.basic import refresh_stock_basic as run_refresh_stock_basic
from stock_sync.sync.basic import refresh_ths_index as run_refresh_ths_index
from stock_sync.sync.basic import refresh_trade_cal as run_refresh_trade_cal
from stock_sync.sync.consistency import check_consistency as run_check_consistency
from stock_sync.sync.consistency import format_consistency_report, parse_market_tables
from stock_sync.sync.dates import parse_date
from stock_sync.sync.index_daily import backfill_index_daily as run_backfill_index_daily
from stock_sync.sync.index_daily import sync_index_daily as run_sync_index_daily
from stock_sync.sync.market import MarketSyncResult, sync_market_table
from stock_sync.sync.periodic import (
    PeriodicSyncResult,
    backfill_all_periodic_tables,
    backfill_periodic_table,
    sync_periodic_table,
)
from stock_sync.sync.datasets import MARKET_DATASETS, MarketDataset
from stock_sync.sync.status import MARKET_TABLES
from stock_sync.sync.status import all_market_gaps as run_all_market_gaps
from stock_sync.sync.status import format_status_table, format_table_gaps
from stock_sync.sync.status import market_day_status as run_market_day_status
from stock_sync.sync.status import table_gaps as run_table_gaps
from stock_sync.task_status import TaskStatus

app = typer.Typer(
    add_completion=False,
    help="Sync Tushare A-share daily research data into PostgreSQL and TimescaleDB.",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"stock-sync {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the stock-sync version and exit.",
    ),
) -> None:
    configure_logging()


@app.command("config")
def show_config() -> None:
    """Show non-secret runtime configuration."""
    settings = get_settings()
    typer.echo(f"database_url_configured={bool(settings.database_url)}")
    typer.echo(f"tushare_token_configured={bool(settings.tushare_token)}")
    typer.echo(f"tushare_api_url_configured={bool(settings.tushare_api_url)}")
    typer.echo(f"default_start_date={settings.default_start_date.isoformat()}")
    typer.echo(f"trade_cal_start_date={settings.trade_cal_start_date.isoformat()}")
    typer.echo(f"trade_cal_end_date={settings.trade_cal_end_date.isoformat()}")
    typer.echo(f"request_sleep_seconds={settings.request_sleep_seconds}")
    typer.echo(f"max_retries={settings.max_retries}")
    typer.echo(f"retry_wait_seconds={settings.retry_wait_seconds}")
    typer.echo(f"log_dir={settings.log_dir}")
    typer.echo(f"log_retention_days={settings.log_retention_days}")
    typer.echo(f"log_level={settings.log_level}")
    typer.echo(f"index_daily_codes={','.join(settings.index_daily_codes)}")


@app.command("init-db")
def init_db() -> None:
    """Create database tables, TimescaleDB hypertables, and compression policies."""
    run_init_db()
    typer.echo("database initialized")


@app.command("refresh-trade-cal")
def refresh_trade_cal() -> None:
    """Refresh trade_cal with the configured date range."""
    result = run_refresh_trade_cal()
    typer.echo(f"{result.table_name} refreshed rows={result.row_count} run_id={result.run_id}")


@app.command("refresh-stock-basic")
def refresh_stock_basic() -> None:
    """Refresh stock_basic by fetching L, D, and P list statuses."""
    result = run_refresh_stock_basic()
    typer.echo(f"{result.table_name} refreshed rows={result.row_count} run_id={result.run_id}")


@app.command("refresh-index-basic")
def refresh_index_basic() -> None:
    """Refresh index_basic by fetching multiple index markets and merging."""
    result = run_refresh_index_basic()
    typer.echo(f"{result.table_name} refreshed rows={result.row_count} run_id={result.run_id}")


@app.command("refresh-ths-index")
def refresh_ths_index() -> None:
    """Refresh ths_index by fetching all THS sector indexes."""
    result = run_refresh_ths_index()
    typer.echo(f"{result.table_name} refreshed rows={result.row_count} run_id={result.run_id}")


DateOption = Annotated[str | None, typer.Option("--date", help="Trading date in YYYY-MM-DD format.")]
LatestOpenOption = Annotated[bool, typer.Option("--latest-open", help="Use the latest open trading day from trade_cal.")]
ForceOption = Annotated[bool, typer.Option("--force", help="Rewrite even when the task is already success.")]
StartOption = Annotated[str | None, typer.Option("--start", help="Start date in YYYY-MM-DD format.")]
EndOption = Annotated[str | None, typer.Option("--end", help="End date in YYYY-MM-DD format.")]
DecompressOption = Annotated[bool, typer.Option("--decompress", help="Allow decompressing compressed TimescaleDB chunks before rewrite.")]
AllMarketTablesOption = Annotated[bool, typer.Option("--all-market-tables", help="Check gaps across all market tables.")]
TableOption = Annotated[str | None, typer.Option("--table", help="Market table to check.")]
TablesOption = Annotated[
    str | None,
    typer.Option("--tables", help="Comma-separated market tables."),
]
SampleSizeOption = Annotated[int, typer.Option("--sample-size", min=1, help="Fixed historical sample size.")]
RecentRandomSizeOption = Annotated[int, typer.Option("--recent-random-size", min=0, help="Random samples from recent open days.")]
HistoryRandomSizeOption = Annotated[int, typer.Option("--history-random-size", min=0, help="Random samples from all history.")]
PeriodOption = Annotated[str | None, typer.Option("--period", help="Reporting period end in YYYY-MM-DD or YYYYMMDD format.")]
StartPeriodOption = Annotated[str | None, typer.Option("--start-period", help="Earliest period end (inclusive).")]
EndPeriodOption = Annotated[str | None, typer.Option("--end-period", help="Latest period end (inclusive).")]
PeriodsOption = Annotated[int | None, typer.Option("--periods", min=1, help="Refresh the most recent N reporting periods (implies --force).")]


@app.command("sync")
def sync_cmd(
    table: str = typer.Option(..., "--table", help="Market table name."),
    date_value: DateOption = None,
    latest_open: LatestOpenOption = False,
    force: ForceOption = False,
) -> None:
    """Sync one market table for one trading day."""
    _run_sync(_resolve_dataset(table), date_value, latest_open, force)


@app.command("sync-daily")
def sync_daily(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync daily for one trading day."""
    _run_sync(MARKET_DATASETS["daily"], date_value, latest_open, force)


@app.command("sync-adj-factor")
def sync_adj_factor(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync adj_factor for one trading day."""
    _run_sync(MARKET_DATASETS["adj_factor"], date_value, latest_open, force)


@app.command("sync-daily-basic")
def sync_daily_basic(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync daily_basic for one trading day."""
    _run_sync(MARKET_DATASETS["daily_basic"], date_value, latest_open, force)


@app.command("sync-stk-limit")
def sync_stk_limit(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync stk_limit for one trading day."""
    _run_sync(MARKET_DATASETS["stk_limit"], date_value, latest_open, force)


@app.command("sync-limit-list-d")
def sync_limit_list_d(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync limit_list_d for one trading day."""
    _run_sync(MARKET_DATASETS["limit_list_d"], date_value, latest_open, force)


@app.command("sync-limit-list-ths")
def sync_limit_list_ths(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync limit_list_ths for one trading day."""
    _run_sync(MARKET_DATASETS["limit_list_ths"], date_value, latest_open, force)


@app.command("sync-limit-cpt-list")
def sync_limit_cpt_list(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync limit_cpt_list for one trading day."""
    _run_sync(MARKET_DATASETS["limit_cpt_list"], date_value, latest_open, force)


@app.command("sync-suspend-d")
def sync_suspend_d(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync suspend_d for one trading day."""
    _run_sync(MARKET_DATASETS["suspend_d"], date_value, latest_open, force)


@app.command("sync-stock-st")
def sync_stock_st(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync stock_st for one trading day."""
    _run_sync(MARKET_DATASETS["stock_st"], date_value, latest_open, force)


@app.command("sync-margin-detail")
def sync_margin_detail(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync margin_detail for one trading day."""
    _run_sync(MARKET_DATASETS["margin_detail"], date_value, latest_open, force)


@app.command("sync-ths-daily")
def sync_ths_daily(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync ths_daily for one trading day."""
    _run_sync(MARKET_DATASETS["ths_daily"], date_value, latest_open, force)


@app.command("sync-dc-index")
def sync_dc_index(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync dc_index for one trading day."""
    _run_sync(MARKET_DATASETS["dc_index"], date_value, latest_open, force)


@app.command("sync-dc-daily")
def sync_dc_daily(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync dc_daily for one trading day."""
    _run_sync(MARKET_DATASETS["dc_daily"], date_value, latest_open, force)


@app.command("sync-ths-member")
def sync_ths_member(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync ths_member for one trading day by expanding ths_index codes."""
    _run_sync(MARKET_DATASETS["ths_member"], date_value, latest_open, force)


@app.command("sync-dc-member")
def sync_dc_member(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync dc_member for one trading day by expanding dc_index codes."""
    _run_sync(MARKET_DATASETS["dc_member"], date_value, latest_open, force)


@app.command("sync-moneyflow")
def sync_moneyflow(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync moneyflow for one trading day."""
    _run_sync(MARKET_DATASETS["moneyflow"], date_value, latest_open, force)


@app.command("sync-moneyflow-dc")
def sync_moneyflow_dc(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync moneyflow_dc for one trading day."""
    _run_sync(MARKET_DATASETS["moneyflow_dc"], date_value, latest_open, force)


@app.command("sync-moneyflow-ths")
def sync_moneyflow_ths(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync moneyflow_ths for one trading day."""
    _run_sync(MARKET_DATASETS["moneyflow_ths"], date_value, latest_open, force)


@app.command("sync-moneyflow-cnt-ths")
def sync_moneyflow_cnt_ths(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync moneyflow_cnt_ths for one trading day."""
    _run_sync(MARKET_DATASETS["moneyflow_cnt_ths"], date_value, latest_open, force)


@app.command("sync-moneyflow-ind-ths")
def sync_moneyflow_ind_ths(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync moneyflow_ind_ths for one trading day."""
    _run_sync(MARKET_DATASETS["moneyflow_ind_ths"], date_value, latest_open, force)


@app.command("sync-top-list")
def sync_top_list(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync top_list (Dragon-Tiger list daily detail) for one trading day."""
    _run_sync(MARKET_DATASETS["top_list"], date_value, latest_open, force)


@app.command("sync-top-inst")
def sync_top_inst(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync top_inst (Dragon-Tiger institutional detail) for one trading day."""
    _run_sync(MARKET_DATASETS["top_inst"], date_value, latest_open, force)


@app.command("sync-index-daily")
def sync_index_daily(date_value: DateOption = None, latest_open: LatestOpenOption = False, force: ForceOption = False) -> None:
    """Sync index_daily for one trading day across the configured index pool."""
    trade_date = _resolve_trade_date(date_value, latest_open)
    result = run_sync_index_daily(trade_date=trade_date, force=force)
    typer.echo(_format_market_result(result))


@app.command("backfill")
def backfill_cmd(
    table: str = typer.Option(..., "--table", help="Market table name."),
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill one market table over open trading days."""
    _run_backfill(_resolve_dataset(table), start, end, force, decompress)


@app.command("backfill-daily")
def backfill_daily(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill daily over open trading days."""
    _run_backfill(MARKET_DATASETS["daily"], start, end, force, decompress)


@app.command("backfill-adj-factor")
def backfill_adj_factor(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill adj_factor over open trading days."""
    _run_backfill(MARKET_DATASETS["adj_factor"], start, end, force, decompress)


@app.command("backfill-daily-basic")
def backfill_daily_basic(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill daily_basic over open trading days."""
    _run_backfill(MARKET_DATASETS["daily_basic"], start, end, force, decompress)


@app.command("backfill-stk-limit")
def backfill_stk_limit(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill stk_limit over open trading days."""
    _run_backfill(MARKET_DATASETS["stk_limit"], start, end, force, decompress)


@app.command("backfill-limit-list-d")
def backfill_limit_list_d(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill limit_list_d over open trading days."""
    _run_backfill(MARKET_DATASETS["limit_list_d"], start, end, force, decompress)


@app.command("backfill-limit-list-ths")
def backfill_limit_list_ths(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill limit_list_ths over open trading days."""
    _run_backfill(MARKET_DATASETS["limit_list_ths"], start, end, force, decompress)


@app.command("backfill-limit-cpt-list")
def backfill_limit_cpt_list(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill limit_cpt_list over open trading days."""
    _run_backfill(MARKET_DATASETS["limit_cpt_list"], start, end, force, decompress)


@app.command("backfill-suspend-d")
def backfill_suspend_d(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill suspend_d over open trading days."""
    _run_backfill(MARKET_DATASETS["suspend_d"], start, end, force, decompress)


@app.command("backfill-stock-st")
def backfill_stock_st(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill stock_st over open trading days."""
    _run_backfill(MARKET_DATASETS["stock_st"], start, end, force, decompress)


@app.command("backfill-margin-detail")
def backfill_margin_detail(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill margin_detail over open trading days."""
    _run_backfill(MARKET_DATASETS["margin_detail"], start, end, force, decompress)


@app.command("backfill-ths-daily")
def backfill_ths_daily(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill ths_daily over open trading days."""
    _run_backfill(MARKET_DATASETS["ths_daily"], start, end, force, decompress)


@app.command("backfill-dc-index")
def backfill_dc_index(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill dc_index over open trading days."""
    _run_backfill(MARKET_DATASETS["dc_index"], start, end, force, decompress)


@app.command("backfill-dc-daily")
def backfill_dc_daily(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill dc_daily over open trading days."""
    _run_backfill(MARKET_DATASETS["dc_daily"], start, end, force, decompress)


@app.command("backfill-ths-member")
def backfill_ths_member(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill ths_member over open trading days."""
    _run_backfill(MARKET_DATASETS["ths_member"], start, end, force, decompress)


@app.command("backfill-dc-member")
def backfill_dc_member(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill dc_member over open trading days."""
    _run_backfill(MARKET_DATASETS["dc_member"], start, end, force, decompress)


@app.command("backfill-moneyflow")
def backfill_moneyflow(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill moneyflow over open trading days."""
    _run_backfill(MARKET_DATASETS["moneyflow"], start, end, force, decompress)


@app.command("backfill-moneyflow-dc")
def backfill_moneyflow_dc(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill moneyflow_dc over open trading days."""
    _run_backfill(MARKET_DATASETS["moneyflow_dc"], start, end, force, decompress)


@app.command("backfill-moneyflow-ths")
def backfill_moneyflow_ths(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill moneyflow_ths over open trading days."""
    _run_backfill(MARKET_DATASETS["moneyflow_ths"], start, end, force, decompress)


@app.command("backfill-moneyflow-cnt-ths")
def backfill_moneyflow_cnt_ths(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill moneyflow_cnt_ths over open trading days."""
    _run_backfill(MARKET_DATASETS["moneyflow_cnt_ths"], start, end, force, decompress)


@app.command("backfill-moneyflow-ind-ths")
def backfill_moneyflow_ind_ths(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill moneyflow_ind_ths over open trading days."""
    _run_backfill(MARKET_DATASETS["moneyflow_ind_ths"], start, end, force, decompress)


@app.command("backfill-top-list")
def backfill_top_list(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill top_list over open trading days."""
    _run_backfill(MARKET_DATASETS["top_list"], start, end, force, decompress)


@app.command("backfill-top-inst")
def backfill_top_inst(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill top_inst over open trading days."""
    _run_backfill(MARKET_DATASETS["top_inst"], start, end, force, decompress)


@app.command("backfill-index-daily")
def backfill_index_daily(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill index_daily over open trading days using per-code range fetches."""
    result = run_backfill_index_daily(
        start_date=_parse_optional_date(start),
        end_date=_parse_optional_date(end),
        force=force,
        decompress=decompress,
    )
    typer.echo(_format_backfill_result(result))


@app.command("backfill-all")
def backfill_all(
    start: StartOption = None,
    end: EndOption = None,
    force: ForceOption = False,
    decompress: DecompressOption = False,
) -> None:
    """Backfill every market table concurrently (one worker per table)."""
    result = backfill_all_market_tables(
        start_date=_parse_optional_date(start),
        end_date=_parse_optional_date(end),
        force=force,
        decompress=decompress,
    )
    typer.echo(_format_all_backfill_result(result))
    if not result.all_succeeded:
        raise typer.Exit(1)


@app.command("sync-fina-indicator")
def sync_fina_indicator(period: PeriodOption = None, force: ForceOption = False) -> None:
    """Sync fina_indicator for one reporting period (quarter end)."""
    _run_sync_periodic("fina_indicator", period, force)


@app.command("sync-forecast")
def sync_forecast(period: PeriodOption = None, force: ForceOption = False) -> None:
    """Sync forecast for one reporting period."""
    _run_sync_periodic("forecast", period, force)


@app.command("sync-express")
def sync_express(period: PeriodOption = None, force: ForceOption = False) -> None:
    """Sync express for one reporting period."""
    _run_sync_periodic("express", period, force)


@app.command("backfill-fina-indicator")
def backfill_fina_indicator(
    periods: PeriodsOption = 4,
    start_period: StartPeriodOption = None,
    end_period: EndPeriodOption = None,
    force: ForceOption = False,
) -> None:
    """Backfill fina_indicator by reporting period.

    Default: refresh the most recent --periods quarter-ends (always rewrites,
    since restatements arrive for months after announcement). --force is a
    no-op in this mode. Pass --start-period and --end-period for an explicit
    range; in that mode --force controls whether already-success periods are
    re-fetched.
    """
    _run_backfill_periodic("fina_indicator", periods, start_period, end_period, force)


@app.command("backfill-forecast")
def backfill_forecast(
    periods: PeriodsOption = 4,
    start_period: StartPeriodOption = None,
    end_period: EndPeriodOption = None,
    force: ForceOption = False,
) -> None:
    """Backfill forecast by reporting period.

    Default: refresh the most recent --periods quarter-ends (--force is a
    no-op in this mode since periods-mode always rewrites). Pass
    --start-period and --end-period for an explicit range; --force then
    controls whether already-success periods are re-fetched.
    """
    _run_backfill_periodic("forecast", periods, start_period, end_period, force)


@app.command("backfill-express")
def backfill_express(
    periods: PeriodsOption = 4,
    start_period: StartPeriodOption = None,
    end_period: EndPeriodOption = None,
    force: ForceOption = False,
) -> None:
    """Backfill express by reporting period.

    Default: refresh the most recent --periods quarter-ends (--force is a
    no-op in this mode since periods-mode always rewrites). Pass
    --start-period and --end-period for an explicit range; --force then
    controls whether already-success periods are re-fetched.
    """
    _run_backfill_periodic("express", periods, start_period, end_period, force)


@app.command("backfill-fundamentals-all")
def backfill_fundamentals_all(periods: PeriodsOption = 4) -> None:
    """Refresh the most recent N periods for every fundamentals table."""
    if periods is None:
        periods = 4
    results = backfill_all_periodic_tables(periods=periods)
    for result in results.values():
        typer.echo(_format_backfill_result(result))
    typer.echo(f"backfill-fundamentals-all summary: tables={len(results)} periods={periods}")


def _run_sync(dataset: MarketDataset, date_value: str | None, latest_open: bool, force: bool) -> None:
    trade_date = _resolve_trade_date(date_value, latest_open)
    result = sync_market_table(dataset.name, trade_date=trade_date, force=force)
    typer.echo(_format_market_result(result))


def _run_backfill(dataset: MarketDataset, start: str | None, end: str | None, force: bool, decompress: bool) -> None:
    result = backfill_market_table(
        dataset.name,
        start_date=_parse_optional_date(start),
        end_date=_parse_optional_date(end),
        force=force,
        decompress=decompress,
    )
    typer.echo(_format_backfill_result(result))


def _run_sync_periodic(table_name: str, period: str | None, force: bool) -> None:
    if period is None:
        raise typer.BadParameter("--period is required (YYYY-MM-DD or YYYYMMDD)")
    period_end = _parse_period(period)
    result = sync_periodic_table(table_name, period_end, force=force)
    typer.echo(_format_periodic_result(result))


def _run_backfill_periodic(
    table_name: str,
    periods: int | None,
    start_period: str | None,
    end_period: str | None,
    force: bool,
) -> None:
    if start_period is not None or end_period is not None:
        if start_period is None or end_period is None:
            raise typer.BadParameter("--start-period and --end-period must both be provided")
        result = backfill_periodic_table(
            table_name,
            start_period=_parse_period(start_period),
            end_period=_parse_period(end_period),
            force=force,
        )
    else:
        effective_periods = periods if periods is not None else 4
        result = backfill_periodic_table(table_name, periods=effective_periods)
    typer.echo(_format_backfill_result(result))


def _parse_period(value: str) -> date:
    cleaned = value.strip()
    if len(cleaned) == 8 and cleaned.isdigit():
        return date(int(cleaned[:4]), int(cleaned[4:6]), int(cleaned[6:8]))
    return parse_date(cleaned)


def _resolve_dataset(table: str) -> MarketDataset:
    if table not in MARKET_DATASETS:
        raise typer.BadParameter(f"--table must be one of: {', '.join(MARKET_DATASETS)}")
    return MARKET_DATASETS[table]


@app.command("status")
def status(
    date_value: DateOption = None,
    start: StartOption = None,
    end: EndOption = None,
) -> None:
    """Show market-day sync completeness."""
    start_date, end_date = _resolve_status_range(date_value, start, end)
    rows = run_market_day_status(start_date, end_date)
    typer.echo(format_status_table(rows))
    if any(not row.is_complete for row in rows):
        raise typer.Exit(1)


@app.command("gaps")
def gaps(
    table: TableOption = None,
    all_market_tables: AllMarketTablesOption = False,
    start: StartOption = None,
    end: EndOption = None,
) -> None:
    """Show missing or non-success market sync dates."""
    start_date, end_date = _resolve_optional_range(start, end)
    if bool(table) == all_market_tables:
        raise typer.BadParameter("Provide exactly one of --table or --all-market-tables")

    if table:
        if table not in MARKET_TABLES:
            raise typer.BadParameter(f"--table must be one of: {', '.join(MARKET_TABLES)}")
        table_rows = run_table_gaps(table, start_date=start_date, end_date=end_date)
        typer.echo(format_table_gaps(table_rows))
        if table_rows:
            raise typer.Exit(1)
        return

    rows = run_all_market_gaps(start_date=start_date, end_date=end_date)
    typer.echo(format_status_table(rows))
    if rows:
        raise typer.Exit(1)


@app.command("check-consistency")
def check_consistency(
    start: StartOption = None,
    end: EndOption = None,
    tables: TablesOption = None,
    sample_size: SampleSizeOption = 5,
    recent_random_size: RecentRandomSizeOption = 3,
    history_random_size: HistoryRandomSizeOption = 5,
) -> None:
    """Sample-check database data against Tushare source data."""
    settings = get_settings()
    start_date = parse_date(start) if start is not None else settings.default_start_date
    end_date = parse_date(end) if end is not None else latest_checkable_trade_date()
    if start_date > end_date:
        raise typer.BadParameter("--start must be not later than --end")

    try:
        selected_tables = parse_market_tables(tables)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    result = run_check_consistency(
        start_date=start_date,
        end_date=end_date,
        tables=selected_tables,
        fixed_sample_count=sample_size,
        recent_random_size=recent_random_size,
        history_random_size=history_random_size,
    )
    typer.echo(format_consistency_report(result))
    if not result.passed:
        raise typer.Exit(1)


def _resolve_trade_date(date_value: str | None, latest_open: bool) -> date:
    if bool(date_value) == latest_open:
        raise typer.BadParameter("Provide exactly one of --date or --latest-open")
    if latest_open:
        return latest_open_trade_date()
    assert date_value is not None
    return parse_date(date_value)


def _resolve_status_range(date_value: str | None, start: str | None, end: str | None) -> tuple[date, date]:
    has_date = date_value is not None
    has_range = start is not None or end is not None
    if has_date == has_range:
        raise typer.BadParameter("Provide either --date or both --start and --end")
    if has_date:
        parsed = parse_date(date_value)
        return parsed, parsed
    if start is None or end is None:
        raise typer.BadParameter("Provide both --start and --end")
    start_date = parse_date(start)
    end_date = parse_date(end)
    if start_date > end_date:
        raise typer.BadParameter("--start must be not later than --end")
    return start_date, end_date


def _resolve_optional_range(start: str | None, end: str | None) -> tuple[date, date]:
    settings = get_settings()
    start_date = parse_date(start) if start is not None else settings.default_start_date
    end_date = parse_date(end) if end is not None else latest_checkable_trade_date()
    if start_date > end_date:
        raise typer.BadParameter("--start must be not later than --end")
    return start_date, end_date


def _parse_optional_date(value: str | None) -> date | None:
    if value is None:
        return None
    return parse_date(value)


def _format_market_result(result: object) -> str:
    return (
        f"{result.table_name} {result.trade_date.isoformat()} "
        f"status={result.status} rows={result.row_count} run_id={result.run_id}"
    )


def _format_periodic_result(result: PeriodicSyncResult) -> str:
    return (
        f"{result.table_name} period={result.period_end.isoformat()} "
        f"status={result.status} rows={result.row_count} run_id={result.run_id}"
    )


def _format_backfill_result(result: object) -> str:
    success = result.status_counts.get(TaskStatus.SUCCESS, 0)
    skipped = result.status_counts.get(TaskStatus.SKIPPED, 0)
    waiting_data = result.status_counts.get(TaskStatus.WAITING_DATA, 0)
    failed = result.status_counts.get(TaskStatus.FAILED, 0)
    return (
        f"{result.table_name} backfill {result.start_date.isoformat()}..{result.end_date.isoformat()} "
        f"dates={result.total_dates} success={success} skipped={skipped} "
        f"waiting_data={waiting_data} failed={failed} run_id={result.run_id}"
    )


def _format_all_backfill_result(result: AllBackfillResult) -> str:
    lines = [_format_backfill_result(item) for item in result.results.values()]
    for table_name, message in result.errors.items():
        lines.append(f"{table_name} backfill failed: {message}")
    lines.append(
        f"backfill-all summary: ok={len(result.results)} failed={len(result.errors)}"
    )
    return "\n".join(lines)


def run_app() -> None:
    try:
        app()
    except StockSyncError as exc:
        logging.getLogger(__name__).error("command_failed", extra={"error_message": str(exc)})
        typer.echo(f"Error: {exc}", err=True)
        raise SystemExit(1)


if __name__ == "__main__":
    run_app()
