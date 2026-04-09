from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eval_prevs.engine import run_pipeline
from eval_prevs.metrics import horizon_bucket
from eval_prevs.reporting import build_article_rankings
from eval_prevs.utils import parse_number, week_ending_friday


FORECAST_FILE_A = """SOS;AE1;A1;03102025;100.000 ;000000000000000A1
SOS;AE1;A1;03102025;20.000 ;000000000000000A1
SOS;AE1;A1;10102025;80.000 ;000000000000000A1
SOS;AE1;A2;03102025;50.000 ;000000000000000A2
"""

FORECAST_FILE_B = """SOS;AE1;A1;03102025;90.000 ;000000000000000A1
SOS;AE1;A2;03102025;60.000 ;000000000000000A2
SOS;AE1;A1;10102025;70.000 ;000000000000000A1
"""

ACTUAL_FILE = "\"N° commande\";\"Type commande\";\"Pays\";\"Client\";\"Article\";\"Date commande\";\"Qté commande\";\"Date livraison demandée\";\"Date livraison acceptée\";\"Date expédition réelle\";\"Date expédition demandée\";\"Qté totale livrée\";\"Date dernier BL\";\"Nb BL\";\"In Full?\";\"On Time?\";\"OTIF?\";\"\"\n" \
    "\"C1\";\"NOR\";\"FR\";\"Client\";\"A1\";\"01/09/2025\";120;\"02/10/2025\";\"02/10/2025\";\"02/10/2025\";\"02/10/2025\";120;\"02/10/2025\";1;\"OUI\";\"OUI\";\"OUI\";\n" \
    "\"C2\";\"NOR\";\"FR\";\"Client\";\"A1\";\"01/09/2025\";80;\"10/10/2025\";\"10/10/2025\";\"10/10/2025\";\"10/10/2025\";80;\"10/10/2025\";1;\"OUI\";\"OUI\";\"OUI\";\n" \
    "\"C3\";\"NOR\";\"FR\";\"Client\";\"A2\";\"01/09/2025\";50;\"03/10/2025\";\"03/10/2025\";\"03/10/2025\";\"03/10/2025\";50;\"03/10/2025\";1;\"OUI\";\"OUI\";\"OUI\";\n" \
    "\"C4\";\"NOR\";\"FR\";\"Client\";\"A3\";\"01/09/2025\";40;\"03/10/2025\";\"03/10/2025\";\"03/10/2025\";\"03/10/2025\";40;\"03/10/2025\";1;\"OUI\";\"OUI\";\"OUI\";\n"


class PipelineTests(unittest.TestCase):
    def test_week_ending_friday(self) -> None:
        self.assertEqual(str(week_ending_friday(__import__("datetime").date(2025, 10, 2))), "2025-10-03")
        self.assertEqual(str(week_ending_friday(__import__("datetime").date(2025, 10, 3))), "2025-10-03")
        self.assertEqual(str(week_ending_friday(__import__("datetime").date(2025, 10, 4))), "2025-10-10")

    def test_parse_number(self) -> None:
        self.assertEqual(parse_number("150.000 "), 150.0)
        self.assertEqual(parse_number("1 234,5"), 1234.5)

    def test_horizon_bucket(self) -> None:
        self.assertEqual(horizon_bucket(12), "lte_30")
        self.assertEqual(horizon_bucket(45), "days_31_90")
        self.assertEqual(horizon_bucket(120), "gt_90")

    def test_pipeline_latest_snapshot_before_period(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir_name:
            temp_dir = Path(temp_dir_name)
            forecast_dir = temp_dir / "prevs"
            forecast_dir.mkdir()
            actual_file = temp_dir / "ZOTIF.csv"
            output_dir = temp_dir / "out"

            (forecast_dir / "AG1050_20250907200039.CSV").write_text(FORECAST_FILE_A, encoding="utf-8")
            (forecast_dir / "AG1050_20250921200059.CSV").write_text(FORECAST_FILE_B, encoding="utf-8")
            actual_file.write_text(ACTUAL_FILE, encoding="cp1252")

            result = run_pipeline(
                forecast_dir=forecast_dir,
                actual_file=actual_file,
                output_dir=output_dir,
                tolerance=0.2,
                selection_rule="latest_snapshot_before_period",
            )

            self.assertEqual(len(result.comparison), 3)
            self.assertEqual(sorted(result.metrics_by_month["reporting_month"].tolist()), ["2025-10"])
            a1_week1 = result.comparison.loc[
                (result.comparison["article"] == "A1")
                & (result.comparison["week_end"].astype(str) == "2025-10-03")
            ].iloc[0]
            self.assertEqual(a1_week1["forecast_qty"], 90.0)
            self.assertEqual(a1_week1["actual_qty"], 120.0)

            metrics = result.metrics_global.iloc[0].to_dict()
            self.assertAlmostEqual(metrics["actual_qty_sum"], 250.0)
            self.assertAlmostEqual(metrics["forecast_qty_sum"], 220.0)
            self.assertAlmostEqual(metrics["wape"], 0.2)
            self.assertAlmostEqual(metrics["bias"], -0.12)
            self.assertAlmostEqual(metrics["mape"], (0.25 + 0.125 + 0.2) / 3)
            self.assertAlmostEqual(metrics["pct_lines_in_tolerance"], 2 / 3)
            self.assertAlmostEqual(metrics["coverage_lines"], 1.0)
            self.assertAlmostEqual(metrics["coverage_volume"], 1.0)

            coverage = result.coverage_report.iloc[0].to_dict()
            self.assertEqual(coverage["forecast_without_actual_periods"], 0)
            self.assertEqual(coverage["actual_without_forecast_periods"], 0)

            quality_report = json.loads((output_dir / "quality_report.json").read_text(encoding="utf-8"))
            self.assertEqual(quality_report["forecast_files_count"], 2)
            self.assertEqual(quality_report["common_articles_count"], 2)

    def test_pipeline_reporting_month_filter(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir_name:
            temp_dir = Path(temp_dir_name)
            forecast_dir = temp_dir / "prevs"
            forecast_dir.mkdir()
            actual_file = temp_dir / "ZOTIF.csv"
            output_dir = temp_dir / "out"

            forecast_content = (
                "SOS;AE1;A1;27032026;100.000 ;000000000000000A1\n"
                "SOS;AE1;A1;03042026;90.000 ;000000000000000A1\n"
            )
            actual_content = "\"N° commande\";\"Type commande\";\"Pays\";\"Client\";\"Article\";\"Date commande\";\"Qté commande\";\"Date livraison demandée\";\"Date livraison acceptée\";\"Date expédition réelle\";\"Date expédition demandée\";\"Qté totale livrée\";\"Date dernier BL\";\"Nb BL\";\"In Full?\";\"On Time?\";\"OTIF?\";\"\"\n" \
                "\"C1\";\"NOR\";\"FR\";\"Client\";\"A1\";\"01/03/2026\";100;\"27/03/2026\";\"27/03/2026\";\"27/03/2026\";\"27/03/2026\";100;\"27/03/2026\";1;\"OUI\";\"OUI\";\"OUI\";\n" \
                "\"C2\";\"NOR\";\"FR\";\"Client\";\"A1\";\"01/03/2026\";90;\"03/04/2026\";\"03/04/2026\";\"03/04/2026\";\"03/04/2026\";90;\"03/04/2026\";1;\"OUI\";\"OUI\";\"OUI\";\n"

            (forecast_dir / "AG1050_20260301230052.CSV").write_text(forecast_content, encoding="utf-8")
            actual_file.write_text(actual_content, encoding="cp1252")

            result = run_pipeline(
                forecast_dir=forecast_dir,
                actual_file=actual_file,
                output_dir=output_dir,
                reporting_month="2026-03",
            )

            self.assertEqual(len(result.comparison), 1)
            self.assertEqual(result.metrics_global.iloc[0]["matched_actual_periods"], 1)
            self.assertEqual(result.metrics_by_month.iloc[0]["reporting_month"], "2026-03")

    def test_article_rankings_respect_min_periods(self) -> None:
        import pandas as pd

        metrics = pd.DataFrame(
            [
                {"article": "A", "matched_actual_periods": 1, "actual_qty_sum": 100.0, "wape": 0.0, "bias": 0.0, "pct_lines_in_tolerance": 1.0},
                {"article": "B", "matched_actual_periods": 3, "actual_qty_sum": 300.0, "wape": 0.1, "bias": 0.0, "pct_lines_in_tolerance": 1.0},
                {"article": "C", "matched_actual_periods": 4, "actual_qty_sum": 400.0, "wape": 0.5, "bias": 0.2, "pct_lines_in_tolerance": 0.25},
            ]
        )

        best, worst = build_article_rankings(
            metrics,
            top_n=10,
            min_periods=3,
            min_actual_volume=0.0,
        )

        self.assertEqual(best["article"].tolist(), ["B", "C"])
        self.assertEqual(worst["article"].tolist(), ["C", "B"])


if __name__ == "__main__":
    unittest.main()
