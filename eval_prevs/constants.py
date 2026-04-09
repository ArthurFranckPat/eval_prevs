"""Centralized constants for the forecast reliability pipeline."""

from __future__ import annotations

WEEK_BUCKET = "week-ending-friday"
PRIMARY_SELECTION_RULE = "latest_snapshot_before_period"
SUPPORTED_SELECTION_RULES = (
    "latest_snapshot_before_period",
    "fixed_lag_days",
    "all_snapshots",
)
HORIZON_BUCKETS = (
    ("lte_30", 0, 30),
    ("days_31_90", 31, 90),
    ("gt_90", 91, None),
)
