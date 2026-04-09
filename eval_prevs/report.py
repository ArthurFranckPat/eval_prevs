"""CLI for business-ready reliability reports."""

from __future__ import annotations

import argparse
from pathlib import Path

from .constants import PRIMARY_SELECTION_RULE, SUPPORTED_SELECTION_RULES
from .engine import run_pipeline
from .reporting import build_article_rankings, build_report_summary, write_report_outputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Business report for weekly forecast reliability")
    parser.add_argument("--forecast-dir", type=Path, default=Path("data/prevs"))
    parser.add_argument("--actual-file", type=Path, default=Path("data/cdes/ZOTIF.csv"))
    parser.add_argument("--reporting-month", type=str, required=True, help="Month in YYYY-MM")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--tolerance", type=float, default=0.2)
    parser.add_argument("--selection-rule", choices=SUPPORTED_SELECTION_RULES, default=PRIMARY_SELECTION_RULE)
    parser.add_argument("--fixed-lag-days", type=int, default=None)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--min-periods", type=int, default=3)
    parser.add_argument("--min-actual-volume", type=float, default=0.0)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    output_dir = args.output_dir or Path("out") / f"report-{args.reporting_month}"

    result = run_pipeline(
        forecast_dir=args.forecast_dir,
        actual_file=args.actual_file,
        output_dir=output_dir,
        tolerance=args.tolerance,
        selection_rule=args.selection_rule,
        fixed_lag_days=args.fixed_lag_days,
        reporting_month=args.reporting_month,
    )
    best, worst = build_article_rankings(
        result.metrics_by_article,
        top_n=args.top,
        min_periods=args.min_periods,
        min_actual_volume=args.min_actual_volume,
    )
    summary = build_report_summary(
        result,
        reporting_month=args.reporting_month,
        top_n=args.top,
        min_periods=args.min_periods,
        min_actual_volume=args.min_actual_volume,
    )
    write_report_outputs(output_dir, summary, best, worst)

    print(f"Reporting month: {args.reporting_month}")
    print("Global metrics")
    print(result.metrics_global.to_string(index=False))
    print("\nBy horizon")
    print(result.metrics_by_horizon.to_string(index=False))
    print(f"\nBest articles by WAPE (top {args.top}, min_periods={args.min_periods}, min_actual_volume={args.min_actual_volume:g})")
    print(best.to_string(index=False) if not best.empty else "No article matches the ranking filters.")
    print(f"\nWorst articles by WAPE (top {args.top}, min_periods={args.min_periods}, min_actual_volume={args.min_actual_volume:g})")
    print(worst.to_string(index=False) if not worst.empty else "No article matches the ranking filters.")


if __name__ == "__main__":
    main()
