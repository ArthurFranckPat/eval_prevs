"""Data loading and normalization."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .utils import normalize_article, parse_forecast_snapshot, parse_number, week_ending_friday


@dataclass
class LoadedData:
    forecasts: pd.DataFrame
    actuals: pd.DataFrame
    quality_report: dict[str, object]


def load_forecasts(forecast_dir: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    files = sorted(path for path in forecast_dir.iterdir() if path.is_file() and path.suffix.lower() == ".csv")
    frames: list[pd.DataFrame] = []
    raw_rows = 0

    for path in files:
        df = pd.read_csv(
            path,
            sep=";",
            header=None,
            names=["forecast_type", "site", "article", "target_date", "forecast_qty", "article_padded"],
            dtype=str,
            encoding="utf-8-sig",
        )
        raw_rows += len(df)
        df["snapshot_date"] = parse_forecast_snapshot(path)
        frames.append(df)

    if not frames:
        raise FileNotFoundError(f"No forecast CSV found in {forecast_dir}")

    forecast = pd.concat(frames, ignore_index=True)
    forecast["article"] = forecast["article"].map(normalize_article)
    forecast["article_padded"] = forecast["article_padded"].fillna("").map(normalize_article)
    forecast["target_date"] = pd.to_datetime(forecast["target_date"], format="%d%m%Y").dt.date
    forecast["week_end"] = forecast["target_date"].map(week_ending_friday)
    forecast["reporting_month"] = pd.to_datetime(forecast["week_end"]).dt.strftime("%Y-%m")
    forecast["forecast_qty"] = forecast["forecast_qty"].map(parse_number)
    forecast["horizon_days"] = (pd.to_datetime(forecast["week_end"]) - pd.to_datetime(forecast["snapshot_date"])).dt.days
    forecast["has_positive_qty"] = forecast["forecast_qty"] > 0

    duplicate_mask = forecast.duplicated(subset=["snapshot_date", "article", "week_end"], keep=False)
    duplicate_groups = (
        forecast.loc[duplicate_mask, ["snapshot_date", "article", "week_end"]]
        .drop_duplicates()
        .shape[0]
    )

    aggregated = (
        forecast.groupby(
            [
                "snapshot_date",
                "forecast_type",
                "site",
                "article",
                "article_padded",
                "target_date",
                "week_end",
                "reporting_month",
                "horizon_days",
            ],
            dropna=False,
            as_index=False,
        )["forecast_qty"]
        .sum()
    )
    collapsed = (
        aggregated.groupby(["snapshot_date", "article", "week_end", "reporting_month", "horizon_days"], as_index=False)
        .agg(
            forecast_qty=("forecast_qty", "sum"),
            forecast_rows=("forecast_qty", "size"),
            forecast_types=("forecast_type", lambda values: "|".join(sorted(set(values)))),
            sites=("site", lambda values: "|".join(sorted(set(values)))),
        )
    )
    snapshot_dates = sorted(collapsed["snapshot_date"].dropna().unique())

    return collapsed, {
        "forecast_files_count": len(files),
        "forecast_rows_raw": raw_rows,
        "forecast_rows_aggregated": int(len(collapsed)),
        "forecast_duplicate_groups": int(duplicate_groups),
        "forecast_snapshot_min": snapshot_dates[0].isoformat() if snapshot_dates else None,
        "forecast_snapshot_max": snapshot_dates[-1].isoformat() if snapshot_dates else None,
        "forecast_nonpositive_qty_rows": int((collapsed["forecast_qty"] <= 0).sum()),
    }


def load_actuals(actual_file: Path) -> tuple[pd.DataFrame, dict[str, object]]:
    raw = pd.read_csv(actual_file, sep=";", encoding="cp1252", dtype=str)
    if raw.columns[-1] == "":
        raw = raw.iloc[:, :-1]

    raw["Article"] = raw["Article"].map(normalize_article)
    raw["Date livraison demandée"] = pd.to_datetime(raw["Date livraison demandée"], format="%d/%m/%Y").dt.date
    raw["Qté commande"] = raw["Qté commande"].map(parse_number)
    raw["week_end"] = raw["Date livraison demandée"].map(week_ending_friday)
    raw["reporting_month"] = pd.to_datetime(raw["week_end"]).dt.strftime("%Y-%m")
    raw["actual_qty"] = raw["Qté commande"]

    nonpositive_rows = int((raw["actual_qty"] <= 0).sum())
    eligible = raw.loc[raw["actual_qty"] > 0].copy()
    actuals = (
        eligible.groupby(["Article", "week_end", "reporting_month"], as_index=False)["actual_qty"]
        .sum()
        .rename(columns={"Article": "article"})
    )

    return actuals, {
        "actual_rows_raw": int(len(raw)),
        "actual_rows_positive_qty": int(len(eligible)),
        "actual_weekly_rows": int(len(actuals)),
        "actual_nonpositive_qty_rows": nonpositive_rows,
        "actual_date_min": raw["Date livraison demandée"].min().isoformat(),
        "actual_date_max": raw["Date livraison demandée"].max().isoformat(),
    }


def load_data(forecast_dir: Path, actual_file: Path) -> LoadedData:
    forecasts, forecast_report = load_forecasts(forecast_dir)
    actuals, actual_report = load_actuals(actual_file)
    return LoadedData(
        forecasts=forecasts,
        actuals=actuals,
        quality_report={**forecast_report, **actual_report},
    )
