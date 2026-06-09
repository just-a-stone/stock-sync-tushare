from __future__ import annotations

from stock_sync.sync.datasets import MARKET_DATASETS, PERIODIC_DATASETS

_NON_MARKET_EXPECTED_COLUMNS: dict[str, tuple[str, ...]] = {
    "stock_basic": (
        "ts_code",
        "symbol",
        "name",
        "area",
        "industry",
        "fullname",
        "enname",
        "cnspell",
        "market",
        "exchange",
        "curr_type",
        "list_status",
        "list_date",
        "delist_date",
        "is_hs",
        "act_name",
        "act_ent_type",
    ),
    "trade_cal": (
        "exchange",
        "cal_date",
        "is_open",
        "pretrade_date",
    ),
    "index_basic": (
        "ts_code",
        "name",
        "fullname",
        "market",
        "publisher",
        "index_type",
        "category",
        "base_date",
        "base_point",
        "list_date",
        "weight_rule",
        "desc",
        "exp_date",
    ),
    "ths_index": (
        "ts_code",
        "name",
        "count",
        "exchange",
        "list_date",
        "type",
    ),
}

_NON_MARKET_DATE_COLUMNS: dict[str, tuple[str, ...]] = {
    "stock_basic": ("list_date", "delist_date"),
    "trade_cal": ("cal_date", "pretrade_date"),
    "index_basic": ("base_date", "list_date", "exp_date"),
    "ths_index": ("list_date",),
}


EXPECTED_COLUMNS: dict[str, tuple[str, ...]] = {
    **_NON_MARKET_EXPECTED_COLUMNS,
    **{dataset.name: dataset.expected_columns for dataset in MARKET_DATASETS.values()},
    **{dataset.name: dataset.expected_columns for dataset in PERIODIC_DATASETS.values()},
}


DATE_COLUMNS: dict[str, tuple[str, ...]] = {
    **_NON_MARKET_DATE_COLUMNS,
    **{dataset.name: dataset.date_columns for dataset in MARKET_DATASETS.values()},
    **{dataset.name: dataset.date_columns for dataset in PERIODIC_DATASETS.values()},
}
