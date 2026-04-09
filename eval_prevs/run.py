"""CLI entrypoint."""

from __future__ import annotations

import argparse
from pathlib import Path

from .constants import PRIMARY_SELECTION_RULE, SUPPORTED_SELECTION_RULES
from .engine import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Weekly forecast reliability pipeline")
    parser.add_argument("--forecast-dir", type=Path, default=Path("data/prevs"))
    parser.add_argument("--actual-file", type=Path, default=Path("data/cdes/ZOTIF.csv"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tolerance", type=float, default=0.2)
    parser.add_argument("--selection-rule", choices=SUPPORTED_SELECTION_RULES, default=PRIMARY_SELECTION_RULE)
    parser.add_argument("--fixed-lag-days", type=int, default=None)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    result = run_pipeline(
        forecast_dir=args.forecast_dir,
        actual_file=args.actual_file,
        output_dir=args.output_dir,
        tolerance=args.tolerance,
        selection_rule=args.selection_rule,
        fixed_lag_days=args.fixed_lag_days,
    )
    print("Run completed")
    print(result.metrics_global.to_string(index=False))


if __name__ == "__main__":
    main()
