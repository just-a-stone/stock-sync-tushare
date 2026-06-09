from __future__ import annotations

from datetime import date, datetime
from math import isnan


def parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def to_api_date(value: str | date) -> str:
    parsed = parse_date(value)
    return parsed.strftime("%Y%m%d")


def from_api_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, float) and isnan(value):
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "nat", "none"}:
        return None
    return datetime.strptime(text, "%Y%m%d").date()
