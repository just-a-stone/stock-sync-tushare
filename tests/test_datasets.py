from __future__ import annotations

import pytest

from stock_sync.sync.datasets import MARKET_DATASETS, PERIODIC_DATASETS
from stock_sync.sync.status import MARKET_TABLES, MARKET_TABLE_START_DATES
from stock_sync.sync.validation import NONNEGATIVE_COLUMNS, UNIQUE_KEYS
from stock_sync.tushare.fields import DATE_COLUMNS, EXPECTED_COLUMNS


def test_registry_covers_all_market_tables() -> None:
    assert tuple(MARKET_DATASETS) == MARKET_TABLES


@pytest.mark.parametrize("name", list(MARKET_DATASETS))
def test_dataset_matches_legacy_constants(name: str) -> None:
    dataset = MARKET_DATASETS[name]
    assert dataset.name == name
    assert dataset.api_name == name
    assert dataset.start_date == MARKET_TABLE_START_DATES[name]
    assert dataset.expected_columns == EXPECTED_COLUMNS[name]
    assert dataset.date_columns == DATE_COLUMNS[name]
    assert dataset.unique_keys == UNIQUE_KEYS[name]
    assert dataset.nonnegative_columns == NONNEGATIVE_COLUMNS.get(name, ())


@pytest.mark.parametrize("name", list(PERIODIC_DATASETS))
def test_periodic_dataset_matches_constants(name: str) -> None:
    dataset = PERIODIC_DATASETS[name]
    assert dataset.name == name
    assert dataset.api_name.endswith("_vip")
    assert dataset.expected_columns == EXPECTED_COLUMNS[name]
    assert dataset.date_columns == DATE_COLUMNS[name]
    assert dataset.unique_keys == UNIQUE_KEYS[name]
    assert "end_date" in dataset.expected_columns
    assert dataset.period_column in dataset.expected_columns
