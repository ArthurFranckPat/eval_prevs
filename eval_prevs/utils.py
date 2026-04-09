"""Shared utility helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import pandas as pd


def week_ending_friday(value: date) -> date:
    """Map a date to the Friday that closes its reporting week."""
    days_until_friday = (4 - value.weekday()) % 7
    return value + timedelta(days=days_until_friday)


def parse_number(raw: object) -> float:
    """Parse quantity strings from both data sources."""
    if raw is None:
        return 0.0
    text = str(raw).strip().replace(" ", "").replace("\xa0", "")
    if not text:
        return 0.0
    normalized = text.replace(",", ".")
    return float(normalized)


def normalize_article(raw: object) -> str:
    return str(raw).strip()


def parse_forecast_snapshot(path: Path) -> date:
    """Extract snapshot date from filenames like AG1050_20250907200039.CSV."""
    token = path.stem.split("_")[1]
    return datetime.strptime(token, "%Y%m%d%H%M%S").date()


def json_ready(value: object) -> object:
    """Convert pandas/numpy/date values to JSON-compatible primitives."""
    if isinstance(value, dict):
        return {key: json_ready(inner_value) for key, inner_value in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if pd.isna(value):
        return None
    return value


def records_to_json_ready(records: Iterable[dict[str, object]]) -> list[dict[str, object]]:
    return [{key: json_ready(value) for key, value in record.items()} for record in records]
