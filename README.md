# Eval Prevs

Pipeline Python pour évaluer la précision des prévisions clients à la maille hebdomadaire.

Hypothèses V1:
- réalisé = `Qté commande`
- date réelle = `Date livraison demandée`
- agrégation = `week-ending-friday`
- règle principale de sélection de snapshot = `latest_snapshot_before_period`

## Lancer le calcul

```powershell
py -3 -m eval_prevs.run --output-dir .\out\latest
py -3 -m eval_prevs.run --output-dir .\out\mars-2026 --reporting-month 2026-03
py -3 -m eval_prevs.report --reporting-month 2026-03 --top 10 --min-periods 3
```

Options utiles:

```powershell
py -3 -m eval_prevs.run --output-dir .\out\latest --tolerance 0.2
py -3 -m eval_prevs.run --output-dir .\out\lag56 --selection-rule fixed_lag_days --fixed-lag-days 56
py -3 -m eval_prevs.run --output-dir .\out\all --selection-rule all_snapshots
```

## Sorties

- `comparison.csv`: rapprochement détaillé article + semaine
- `metrics_global.csv`: synthèse globale
- `metrics_by_article.csv`: métriques par article
- `metrics_by_horizon.csv`: métriques par bucket d’horizon
- `metrics_by_month.csv`: métriques par mois de reporting (`week-ending-friday` en `YYYY-MM`)
- `metrics_by_snapshot.csv`: métriques par snapshot retenu
- `coverage_report.csv`: couverture du rapprochement
- `quality_report.json`: contrôles de qualité et volumes exclus
- `run_manifest.json`: paramètres figés du run
- `article_ranking_best.csv`: meilleurs articles selon le filtre métier du report
- `article_ranking_worst.csv`: articles les moins bien prévus selon le filtre métier du report
- `report_summary.json`: synthèse mensuelle prête à consommer

## Définitions

- `WAPE = sum(abs(f-a)) / sum(a)`
- `BIAIS = sum(f-a) / sum(a)`
- `MAPE = mean(abs(f-a) / a)` ; diagnostic uniquement
- `% lignes dans tolerance = count(APE <= tolerance) / count(lignes appariées)`
- `coverage_lines = matched_actual_periods / eligible_actual_periods`
- `coverage_volume = actual_volume_matched / actual_volume_eligible`

## Lecture métier

Pour répondre à une question comme "quelle est la fiabilité des prévisions pour mars 2026 ?", utiliser:

```powershell
py -3 -m eval_prevs.run --output-dir .\out\mars-2026 --reporting-month 2026-03
```

Le mois est interprété comme le mois de la semaine de reporting `week-ending-friday`.

Pour répondre à des questions comme "quels articles sont les mieux prévus en mars 2026 ?" ou "quels sont les plus mal prévus ?", utiliser:

```powershell
py -3 -m eval_prevs.report --reporting-month 2026-03 --top 10 --min-periods 3
```

Le filtre `--min-periods` évite qu’un article vu une seule fois domine artificiellement les classements.
