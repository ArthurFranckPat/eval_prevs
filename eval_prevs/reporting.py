"""Business-oriented reporting on top of the reliability pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .engine import PipelineResult
from .utils import records_to_json_ready


def filter_article_metrics(
    metrics_by_article: pd.DataFrame,
    *,
    min_periods: int,
    min_actual_volume: float,
) -> pd.DataFrame:
    return metrics_by_article.loc[
        (metrics_by_article["matched_actual_periods"] >= min_periods)
        & (metrics_by_article["actual_qty_sum"] >= min_actual_volume)
    ].copy()


def build_article_rankings(
    metrics_by_article: pd.DataFrame,
    *,
    top_n: int,
    min_periods: int,
    min_actual_volume: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    filtered = filter_article_metrics(
        metrics_by_article,
        min_periods=min_periods,
        min_actual_volume=min_actual_volume,
    )
    if filtered.empty:
        return filtered, filtered

    ranked = filtered.copy()
    ranked["abs_bias"] = ranked["bias"].abs()
    best = ranked.sort_values(
        ["wape", "abs_bias", "pct_lines_in_tolerance", "matched_actual_periods", "actual_qty_sum", "article"],
        ascending=[True, True, False, False, False, True],
    ).head(top_n)
    worst = ranked.sort_values(
        ["wape", "abs_bias", "pct_lines_in_tolerance", "matched_actual_periods", "actual_qty_sum", "article"],
        ascending=[False, False, True, False, False, True],
    ).head(top_n)
    return best.drop(columns=["abs_bias"]), worst.drop(columns=["abs_bias"])


def build_report_summary(
    result: PipelineResult,
    *,
    reporting_month: str | None,
    top_n: int,
    min_periods: int,
    min_actual_volume: float,
) -> dict[str, Any]:
    global_metrics = result.metrics_global.iloc[0].to_dict() if not result.metrics_global.empty else {}
    coverage = result.coverage_report.iloc[0].to_dict() if not result.coverage_report.empty else {}
    best, worst = build_article_rankings(
        result.metrics_by_article,
        top_n=top_n,
        min_periods=min_periods,
        min_actual_volume=min_actual_volume,
    )
    summary = {
        "reporting_month": reporting_month,
        "top_n": top_n,
        "min_periods": min_periods,
        "min_actual_volume": min_actual_volume,
        "global_metrics": global_metrics,
        "coverage": coverage,
        "horizon_summary": result.metrics_by_horizon.to_dict(orient="records"),
        "best_articles": best.to_dict(orient="records"),
        "worst_articles": worst.to_dict(orient="records"),
    }
    return records_to_json_ready([summary])[0]


def write_report_outputs(
    output_dir: Path,
    summary: dict[str, Any],
    best_articles: pd.DataFrame,
    worst_articles: pd.DataFrame,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    best_articles.to_csv(output_dir / "article_ranking_best.csv", index=False)
    worst_articles.to_csv(output_dir / "article_ranking_worst.csv", index=False)
    (output_dir / "report_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
