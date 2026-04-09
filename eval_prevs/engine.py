"""Pipeline orchestration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .constants import PRIMARY_SELECTION_RULE, SUPPORTED_SELECTION_RULES, WEEK_BUCKET
from .io import load_data
from .metrics import build_metric_tables
from .utils import records_to_json_ready


@dataclass
class PipelineResult:
    comparison: pd.DataFrame
    metrics_global: pd.DataFrame
    metrics_by_article: pd.DataFrame
    metrics_by_horizon: pd.DataFrame
    metrics_by_month: pd.DataFrame
    metrics_by_snapshot: pd.DataFrame
    coverage_report: pd.DataFrame
    quality_report: dict[str, Any]
    run_manifest: dict[str, Any]


def _select_eligible_actuals(actuals: pd.DataFrame, forecasts: pd.DataFrame) -> pd.DataFrame:
    common_articles = sorted(set(actuals["article"]) & set(forecasts["article"]))
    return actuals.loc[actuals["article"].isin(common_articles)].copy()


def _filter_reporting_month(
    actuals: pd.DataFrame,
    forecasts: pd.DataFrame,
    reporting_month: str | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if reporting_month is None:
        return actuals, forecasts
    actuals = actuals.loc[actuals["reporting_month"] == reporting_month].copy()
    forecasts = forecasts.loc[forecasts["reporting_month"] == reporting_month].copy()
    return actuals, forecasts


def _select_vintages(
    forecasts: pd.DataFrame,
    actuals: pd.DataFrame,
    selection_rule: str,
    fixed_lag_days: int | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    comparison = actuals.merge(
        forecasts,
        on=["article", "week_end", "reporting_month"],
        how="left",
    )
    comparison = comparison.loc[comparison["snapshot_date"].notna()].copy()
    comparison = comparison.loc[comparison["snapshot_date"] <= comparison["week_end"]].copy()

    if selection_rule == "latest_snapshot_before_period":
        selected = (
            comparison.sort_values(["article", "week_end", "snapshot_date"])
            .groupby(["article", "week_end"], as_index=False)
            .tail(1)
        )
        return selected.reset_index(drop=True), comparison.reset_index(drop=True)

    if selection_rule == "fixed_lag_days":
        if fixed_lag_days is None:
            raise ValueError("fixed_lag_days must be provided when selection_rule='fixed_lag_days'")
        cutoff = comparison["week_end"] - pd.to_timedelta(fixed_lag_days, unit="D")
        eligible = comparison.loc[pd.to_datetime(comparison["snapshot_date"]) <= pd.to_datetime(cutoff)].copy()
        selected = (
            eligible.sort_values(["article", "week_end", "snapshot_date"])
            .groupby(["article", "week_end"], as_index=False)
            .tail(1)
        )
        return selected.reset_index(drop=True), comparison.reset_index(drop=True)

    if selection_rule == "all_snapshots":
        return comparison.reset_index(drop=True), comparison.reset_index(drop=True)

    raise ValueError(f"Unsupported selection_rule '{selection_rule}'")


def _build_coverage_report(eligible_actuals: pd.DataFrame, comparison: pd.DataFrame, forecasts: pd.DataFrame) -> pd.DataFrame:
    matched_keys = comparison[["article", "week_end", "reporting_month"]].drop_duplicates()
    eligible_keys = eligible_actuals[["article", "week_end", "reporting_month", "actual_qty"]].drop_duplicates()
    matched_actuals = eligible_keys.merge(matched_keys, on=["article", "week_end", "reporting_month"], how="inner")
    actual_without_forecast = eligible_keys.merge(
        matched_keys,
        on=["article", "week_end", "reporting_month"],
        how="left",
        indicator=True,
    )
    actual_without_forecast = actual_without_forecast.loc[actual_without_forecast["_merge"] == "left_only"]

    actual_keys = eligible_actuals[["article", "week_end", "reporting_month"]].drop_duplicates()
    forecast_without_actual = forecasts.merge(
        actual_keys,
        on=["article", "week_end", "reporting_month"],
        how="left",
        indicator=True,
    )
    forecast_without_actual = forecast_without_actual.loc[forecast_without_actual["_merge"] == "left_only"]

    return pd.DataFrame(
        [
            {
                "report": "coverage",
                "eligible_actual_periods": int(len(eligible_actuals)),
                "matched_actual_periods": int(len(matched_keys)),
                "actual_without_forecast_periods": int(len(actual_without_forecast)),
                "forecast_without_actual_periods": int(len(forecast_without_actual[["article", "week_end"]].drop_duplicates())),
                "eligible_actual_volume": float(eligible_actuals["actual_qty"].sum()) if not eligible_actuals.empty else 0.0,
                "matched_actual_volume": float(matched_actuals["actual_qty"].sum()) if not matched_actuals.empty else 0.0,
                "actual_without_forecast_volume": float(actual_without_forecast["actual_qty"].sum()) if not actual_without_forecast.empty else 0.0,
            }
        ]
    )


def run_pipeline(
    forecast_dir: Path,
    actual_file: Path,
    output_dir: Path,
    *,
    tolerance: float = 0.2,
    selection_rule: str = PRIMARY_SELECTION_RULE,
    fixed_lag_days: int | None = None,
    reporting_month: str | None = None,
) -> PipelineResult:
    if selection_rule not in SUPPORTED_SELECTION_RULES:
        raise ValueError(f"selection_rule must be one of {SUPPORTED_SELECTION_RULES}")

    loaded = load_data(forecast_dir=forecast_dir, actual_file=actual_file)
    eligible_actuals = _select_eligible_actuals(loaded.actuals, loaded.forecasts)
    eligible_actuals, scoped_forecasts = _filter_reporting_month(
        actuals=eligible_actuals,
        forecasts=loaded.forecasts,
        reporting_month=reporting_month,
    )
    selected_comparison, all_eligible_matches = _select_vintages(
        forecasts=scoped_forecasts,
        actuals=eligible_actuals,
        selection_rule=selection_rule,
        fixed_lag_days=fixed_lag_days,
    )

    coverage_report = _build_coverage_report(eligible_actuals, selected_comparison, scoped_forecasts)
    metric_tables = build_metric_tables(selected_comparison, eligible_actuals, tolerance)

    quality_report = {
        **loaded.quality_report,
        "common_articles_count": int(len(set(loaded.actuals["article"]) & set(loaded.forecasts["article"]))),
        "eligible_actual_periods": int(len(eligible_actuals)),
        "eligible_actual_volume": float(eligible_actuals["actual_qty"].sum()) if not eligible_actuals.empty else 0.0,
        "eligible_matches_before_selection": int(len(all_eligible_matches)),
        "selected_matches": int(len(selected_comparison)),
        "actual_without_forecast_periods": int(coverage_report.loc[0, "actual_without_forecast_periods"]),
        "forecast_without_actual_periods": int(coverage_report.loc[0, "forecast_without_actual_periods"]),
        "selection_rule": selection_rule,
        "fixed_lag_days": fixed_lag_days,
        "bucket": WEEK_BUCKET,
        "reporting_month": reporting_month,
    }

    manifest = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "forecast_dir": str(forecast_dir),
        "actual_file": str(actual_file),
        "output_dir": str(output_dir),
        "bucket": WEEK_BUCKET,
        "selection_rule": selection_rule,
        "fixed_lag_days": fixed_lag_days,
        "reporting_month": reporting_month,
        "tolerance": tolerance,
        "actual_reference": {
            "date_field_alias": "date_livraison_demandee",
            "qty_field_alias": "qte_commande",
        },
        "quality_report": quality_report,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    metric_tables["comparison"].to_csv(output_dir / "comparison.csv", index=False)
    metric_tables["metrics_global"].to_csv(output_dir / "metrics_global.csv", index=False)
    metric_tables["metrics_by_article"].to_csv(output_dir / "metrics_by_article.csv", index=False)
    metric_tables["metrics_by_horizon"].to_csv(output_dir / "metrics_by_horizon.csv", index=False)
    metric_tables["metrics_by_month"].to_csv(output_dir / "metrics_by_month.csv", index=False)
    metric_tables["metrics_by_snapshot"].to_csv(output_dir / "metrics_by_snapshot.csv", index=False)
    coverage_report.to_csv(output_dir / "coverage_report.csv", index=False)
    (output_dir / "quality_report.json").write_text(
        json.dumps(quality_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (output_dir / "run_manifest.json").write_text(
        json.dumps(records_to_json_ready([manifest])[0], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return PipelineResult(
        comparison=metric_tables["comparison"],
        metrics_global=metric_tables["metrics_global"],
        metrics_by_article=metric_tables["metrics_by_article"],
        metrics_by_horizon=metric_tables["metrics_by_horizon"],
        metrics_by_month=metric_tables["metrics_by_month"],
        metrics_by_snapshot=metric_tables["metrics_by_snapshot"],
        coverage_report=coverage_report,
        quality_report=quality_report,
        run_manifest=manifest,
    )
