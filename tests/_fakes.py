from __future__ import annotations

import pandas as pd

from stock_sync.sync.datasets import MarketDataset
from stock_sync.tushare.fields import EXPECTED_COLUMNS


class FakeMarketClient:
    def __init__(
        self,
        empty_dates: set[str] | None = None,
        index_basic_rows: list[dict[str, object]] | None = None,
        index_daily_rows: list[dict[str, object]] | None = None,
    ) -> None:
        self.empty_dates = empty_dates or set()
        self.index_basic_rows = index_basic_rows
        self.index_daily_rows = index_daily_rows
        self.index_daily_range_calls: list[dict[str, str]] = []

    def fetch_market(self, dataset: MarketDataset, trade_date: str) -> pd.DataFrame:
        return getattr(self, f"fetch_{dataset.name}")(trade_date)

    def fetch_daily(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["daily"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": trade_date,
                    "open": 10,
                    "high": 11,
                    "low": 9,
                    "close": 10.5,
                    "pre_close": 10,
                    "change": 0.5,
                    "pct_chg": 5,
                    "vol": 1000,
                    "amount": 10000,
                }
            ],
            columns=EXPECTED_COLUMNS["daily"],
        )

    def fetch_moneyflow_ths(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["moneyflow_ths"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "pct_change": 1.2,
                    "latest": 10.5,
                    "net_amount": -100,
                    "net_d5_amount": 200,
                    "buy_lg_amount": 300,
                    "buy_lg_amount_rate": 1.5,
                    "buy_md_amount": 400,
                    "buy_md_amount_rate": 2.5,
                    "buy_sm_amount": 500,
                    "buy_sm_amount_rate": 3.5,
                }
            ],
            columns=EXPECTED_COLUMNS["moneyflow_ths"],
        )

    def fetch_moneyflow(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["moneyflow"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": trade_date,
                    "buy_sm_vol": 1000,
                    "buy_sm_amount": 100,
                    "sell_sm_vol": 900,
                    "sell_sm_amount": 90,
                    "buy_md_vol": 800,
                    "buy_md_amount": 80,
                    "sell_md_vol": 700,
                    "sell_md_amount": 70,
                    "buy_lg_vol": 600,
                    "buy_lg_amount": 60,
                    "sell_lg_vol": 500,
                    "sell_lg_amount": 50,
                    "buy_elg_vol": 400,
                    "buy_elg_amount": 40,
                    "sell_elg_vol": 300,
                    "sell_elg_amount": 30,
                    "net_mf_vol": 400,
                    "net_mf_amount": 40,
                }
            ],
            columns=EXPECTED_COLUMNS["moneyflow"],
        )

    def fetch_moneyflow_dc(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["moneyflow_dc"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "pct_change": 1.2,
                    "close": 10.5,
                    "net_amount": 100,
                    "net_amount_rate": 1.5,
                    "buy_elg_amount": 200,
                    "buy_elg_amount_rate": 2.5,
                    "buy_lg_amount": 300,
                    "buy_lg_amount_rate": 3.5,
                    "buy_md_amount": -250,
                    "buy_md_amount_rate": -2.0,
                    "buy_sm_amount": -350,
                    "buy_sm_amount_rate": -3.0,
                }
            ],
            columns=EXPECTED_COLUMNS["moneyflow_dc"],
        )

    def fetch_moneyflow_cnt_ths(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["moneyflow_cnt_ths"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "lead_stock": "000001.SZ",
                    "close_price": 10.5,
                    "pct_change": 1.2,
                    "industry_index": 1234.5,
                    "company_num": 10,
                    "pct_change_stock": 1.0,
                    "net_buy_amount": 100,
                    "net_sell_amount": 50,
                    "net_amount": 50,
                }
            ],
            columns=EXPECTED_COLUMNS["moneyflow_cnt_ths"],
        )

    def fetch_moneyflow_ind_ths(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["moneyflow_ind_ths"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "industry": "Banking",
                    "lead_stock": "000001.SZ",
                    "close": 10.5,
                    "pct_change": 1.2,
                    "company_num": 10,
                    "pct_change_stock": 1.0,
                    "close_price": 10.5,
                    "net_buy_amount": 100,
                    "net_sell_amount": 50,
                    "net_amount": 50,
                }
            ],
            columns=EXPECTED_COLUMNS["moneyflow_ind_ths"],
        )

    def fetch_adj_factor(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["adj_factor"])
        return pd.DataFrame(
            [{"ts_code": "000001.SZ", "trade_date": trade_date, "adj_factor": 1.0}],
            columns=EXPECTED_COLUMNS["adj_factor"],
        )

    def fetch_daily_basic(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["daily_basic"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": trade_date,
                    "close": 10.5,
                    "turnover_rate": 1.5,
                    "turnover_rate_f": 1.6,
                    "volume_ratio": 1.0,
                    "pe": 10.0,
                    "pe_ttm": 11.0,
                    "pb": 1.5,
                    "ps": 2.0,
                    "ps_ttm": 2.1,
                    "dv_ratio": 3.0,
                    "dv_ttm": 3.1,
                    "total_share": 1000,
                    "float_share": 800,
                    "free_share": 700,
                    "total_mv": 10500,
                    "circ_mv": 8400,
                }
            ],
            columns=EXPECTED_COLUMNS["daily_basic"],
        )

    def fetch_stk_limit(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["stk_limit"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "pre_close": 10.0,
                    "up_limit": 11.0,
                    "down_limit": 9.0,
                }
            ],
            columns=EXPECTED_COLUMNS["stk_limit"],
        )

    def fetch_limit_list_d(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["limit_list_d"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "industry": "Banking",
                    "name": "Ping An Bank",
                    "close": 10.5,
                    "pct_chg": 10.0,
                    "amount": 100000,
                    "limit_amount": 5000,
                    "float_mv": 1000000,
                    "total_mv": 1200000,
                    "turnover_ratio": 1.5,
                    "fd_amount": 3000,
                    "first_time": "092500",
                    "last_time": "145700",
                    "open_times": 0,
                    "up_stat": "1/1",
                    "limit_times": 1,
                    "limit": "U",
                }
            ],
            columns=EXPECTED_COLUMNS["limit_list_d"],
        )

    def fetch_limit_list_ths(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["limit_list_ths"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "price": 10.5,
                    "pct_chg": 10.0,
                    "open_num": 0,
                    "lu_desc": "Banking",
                    "limit_type": "涨停池",
                    "tag": "首板",
                    "status": "一字板",
                    "limit_order": 1000,
                    "limit_amount": 10500,
                    "turnover_rate": 1.5,
                    "free_float": 1000000,
                    "lu_limit_order": None,
                    "limit_up_suc_rate": 1,
                    "turnover": 0,
                    "market_type": "HS",
                },
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "price": 10.5,
                    "pct_chg": 10.0,
                    "open_num": 0,
                    "lu_desc": "Banking",
                    "limit_type": "连扳池",
                    "tag": "2天2板",
                    "status": "一字板",
                    "limit_order": 1000,
                    "limit_amount": 10500,
                    "turnover_rate": 1.5,
                    "free_float": 1000000,
                    "lu_limit_order": None,
                    "limit_up_suc_rate": 1,
                    "turnover": 0,
                    "market_type": "HS",
                },
            ],
            columns=EXPECTED_COLUMNS["limit_list_ths"],
        )

    def fetch_limit_cpt_list(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["limit_cpt_list"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "885699.TI",
                    "name": "ST Board",
                    "trade_date": trade_date,
                    "days": 1,
                    "up_stat": "3天3板",
                    "cons_nums": 3,
                    "up_nums": 5,
                    "pct_chg": -0.1,
                    "rank": 1,
                }
            ],
            columns=EXPECTED_COLUMNS["limit_cpt_list"],
        )

    def fetch_suspend_d(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["suspend_d"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": trade_date,
                    "suspend_timing": None,
                    "suspend_type": "R",
                }
            ],
            columns=EXPECTED_COLUMNS["suspend_d"],
        )

    def fetch_stock_st(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["stock_st"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "name": "*ST Ping An",
                    "trade_date": trade_date,
                    "type": "ST",
                    "type_name": "Risk Alert",
                }
            ],
            columns=EXPECTED_COLUMNS["stock_st"],
        )

    def fetch_margin_detail(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["margin_detail"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "rzye": 1000,
                    "rqye": 200,
                    "rzmre": 300,
                    "rqyl": 400,
                    "rzche": 50,
                    "rqchl": 60,
                    "rqmcl": 70,
                    "rzrqye": 1200,
                }
            ],
            columns=EXPECTED_COLUMNS["margin_detail"],
        )

    def fetch_ths_index(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "ts_code": "885564.TI",
                    "name": "THS Banking",
                    "count": 42,
                    "exchange": "A",
                    "list_date": "20200101",
                    "type": "N",
                }
            ],
            columns=EXPECTED_COLUMNS["ths_index"],
        )

    def fetch_ths_daily(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["ths_daily"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "885564.TI",
                    "trade_date": trade_date,
                    "open": 1000,
                    "high": 1010,
                    "low": 990,
                    "close": 1005,
                    "pre_close": 995,
                    "avg_price": 1002,
                    "change": 10,
                    "pct_change": 1.0,
                    "vol": 100000,
                    "turnover_rate": 1.5,
                }
            ],
            columns=EXPECTED_COLUMNS["ths_daily"],
        )

    def fetch_dc_index(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["dc_index"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "BK0481.DC",
                    "trade_date": trade_date,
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
            columns=EXPECTED_COLUMNS["dc_index"],
        )

    def fetch_dc_daily(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["dc_daily"])
        return pd.DataFrame(
            [
                {
                    "ts_code": "BK0481.DC",
                    "trade_date": trade_date,
                    "close": 1005,
                    "open": 1000,
                    "high": 1010,
                    "low": 990,
                    "change": 10,
                    "pct_change": 1.0,
                    "vol": 100000,
                    "amount": 200000,
                    "swing": 2.0,
                    "turnover_rate": 1.2,
                    "category": "BK",
                }
            ],
            columns=EXPECTED_COLUMNS["dc_daily"],
        )

    def fetch_ths_member(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["ths_member"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": ts_code,
                    "con_code": "000001.SZ",
                    "con_name": "Ping An Bank",
                }
            ],
            columns=EXPECTED_COLUMNS["ths_member"],
        )

    def fetch_dc_member(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["dc_member"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": ts_code,
                    "con_code": "000001.SZ",
                    "name": "Ping An Bank",
                }
            ],
            columns=EXPECTED_COLUMNS["dc_member"],
        )

    def fetch_top_list(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["top_list"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "name": "Ping An Bank",
                    "close": 10.5,
                    "pct_change": 1.2,
                    "turnover_rate": 1.5,
                    "amount": 100000,
                    "l_sell": 1000,
                    "l_buy": 2000,
                    "l_amount": 3000,
                    "net_amount": 1000,
                    "net_rate": 0.5,
                    "amount_rate": 0.6,
                    "float_values": 100000000,
                    "reason": "daily gain top 5",
                }
            ],
            columns=EXPECTED_COLUMNS["top_list"],
        )

    def fetch_top_inst(self, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["top_inst"])
        return pd.DataFrame(
            [
                {
                    "trade_date": trade_date,
                    "ts_code": "000001.SZ",
                    "exalter": "Branch A",
                    "side": "0",
                    "buy": 5000,
                    "buy_rate": 0.5,
                    "sell": 0,
                    "sell_rate": 0,
                    "net_buy": 5000,
                    "reason": "daily gain top 5",
                }
            ],
            columns=EXPECTED_COLUMNS["top_inst"],
        )

    def fetch_index_basic(self, market: str) -> pd.DataFrame:
        if self.index_basic_rows is None:
            rows = [
                {
                    "ts_code": "000001.SH",
                    "name": "Shanghai Composite",
                    "fullname": "Shanghai Composite Index",
                    "market": market,
                    "publisher": "SSE",
                    "index_type": "Composite",
                    "category": "Composite",
                    "base_date": "19901219",
                    "base_point": 100,
                    "list_date": "19901219",
                    "weight_rule": "market_cap",
                    "desc": "stub",
                    "exp_date": None,
                }
            ] if market == "SSE" else []
        else:
            rows = [row for row in self.index_basic_rows if row.get("market") == market]
        return pd.DataFrame(rows, columns=EXPECTED_COLUMNS["index_basic"])

    def fetch_index_daily(self, ts_code: str, trade_date: str) -> pd.DataFrame:
        if trade_date in self.empty_dates:
            return pd.DataFrame(columns=EXPECTED_COLUMNS["index_daily"])
        if self.index_daily_rows is not None:
            matched = [
                row for row in self.index_daily_rows
                if row.get("ts_code") == ts_code and row.get("trade_date") == trade_date
            ]
            return pd.DataFrame(matched, columns=EXPECTED_COLUMNS["index_daily"])
        return pd.DataFrame(
            [
                {
                    "ts_code": ts_code,
                    "trade_date": trade_date,
                    "open": 3000,
                    "high": 3100,
                    "low": 2900,
                    "close": 3050,
                    "pre_close": 3000,
                    "change": 50,
                    "pct_chg": 1.67,
                    "vol": 100000,
                    "amount": 1000000,
                }
            ],
            columns=EXPECTED_COLUMNS["index_daily"],
        )

    def fetch_index_daily_range(self, ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        self.index_daily_range_calls.append(
            {"ts_code": ts_code, "start_date": start_date, "end_date": end_date}
        )
        if self.index_daily_rows is not None:
            matched = [
                row for row in self.index_daily_rows
                if row.get("ts_code") == ts_code
                and start_date <= row.get("trade_date", "") <= end_date
            ]
            return pd.DataFrame(matched, columns=EXPECTED_COLUMNS["index_daily"])
        # Default: emit one row at start_date.
        return pd.DataFrame(
            [
                {
                    "ts_code": ts_code,
                    "trade_date": start_date,
                    "open": 3000,
                    "high": 3100,
                    "low": 2900,
                    "close": 3050,
                    "pre_close": 3000,
                    "change": 50,
                    "pct_chg": 1.67,
                    "vol": 100000,
                    "amount": 1000000,
                }
            ],
            columns=EXPECTED_COLUMNS["index_daily"],
        )
