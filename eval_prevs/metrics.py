"""Metric calculation helpers."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .constants import HORIZON_BUCKETS


def horizon_bucket(value: int) -> str:
    for label, lower, upper in HORIZON_BUCKETS:
        if value >= lower and (upper is None or value <= upper):
            return label
    return "unknown"


def prepare_metric_frame(comparison: pd.DataFrame, tolerance: float) -> pd.DataFrame:
    frame = comparison.copy()
    frame["error_qty"] = frame["forecast_qty"] - frame["actual_qty"]
    frame["abs_error_qty"] = frame["error_qty"].abs()
    frame["ape"] = frame["abs_error_qty"] / frame["actual_qty"]
    frame["within_tolerance"] = frame["ape"] <= tolerance
    frame["horizon_bucket"] = frame["horizon_days"].map(horizon_bucket)
    return frame


def summarize_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {
            "matched_actual_periods": 0,
            "forecast_qty_sum": 0.0,
            "actual_qty_sum": 0.0,
            "wape": None,
            "bias": None,
            "mape": None,
            "pct_lines_in_tolerance": None,
        }

    actual_sum = frame["actual_qty"].sum()
    return {
        "matched_actual_periods": int(len(frame)),
        "forecast_qty_sum": float(frame["forecast_qty"].sum()),
        "actual_qty_sum": float(actual_sum),
        "wape": float(frame["abs_error_qty"].sum() / actual_sum) if actual_sum else None,
        "bias": float(frame["error_qty"].sum() / actual_sum) if actual_sum else None,
        "mape": float(frame["ape"].mean()),
        "pct_lines_in_tolerance": float(frame["within_tolerance"].mean()),
    }


def add_coverage(metrics: dict[str, Any], eligible: pd.DataFrame) -> dict[str, Any]:
    eligible_count = int(len(eligible))
    eligible_volume = float(eligible["actual_qty"].sum()) if not eligible.empty else 0.0
    matched_count = metrics["matched_actual_periods"]
    matched_volume = metrics["actual_qty_sum"]
    metrics["eligible_actual_periods"] = eligible_count
    metrics["eligible_actual_volume"] = eligible_volume
    metrics["coverage_lines"] = float(matched_count / eligible_count) if eligible_count else None
    metrics["coverage_volume"] = float(matched_volume / eligible_volume) if eligible_volume else None
    return metrics


def build_metric_tables(frame: pd.DataFrame, eligible: pd.DataFrame, tolerance: float) -> dict[str, pd.DataFrame]:
    metric_frame = prepare_metric_frame(frame, tolerance)
    global_metrics = pd.DataFrame([add_coverage(summarize_metrics(metric_frame), eligible)])

    def summarize_by(group_field: str) -> pd.DataFrame:
        rows: list[dict[str, Any]] = []
        for group_value, subset in metric_frame.groupby(group_field):
            row = {group_field: group_value}
            row.update(summarize_metrics(subset))
            rows.append(row)
        return pd.DataFrame(rows)

    by_article = summarize_by("article")
    by_horizon = summarize_by("horizon_bucket")
    by_month = summarize_by("reporting_month")
    by_snapshot = summarize_by("snapshot_date")

    return {
        "comparison": metric_frame,
        "metrics_global": global_metrics,
        "metrics_by_article": by_article,
        "metrics_by_horizon": by_horizon,
        "metrics_by_month": by_month,
        "metrics_by_snapshot": by_snapshot,
    }
