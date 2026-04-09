# Plan RALPLAN-DR - Algo Python de fiabilite des previsions

## Requirements Summary

Construire un algorithme Python capable de mesurer la fiabilite des previsions a partir des fichiers de previsions hebdomadaires sous [data/prevs](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\prevs) et du realise de commandes/livraisons sous [data/cdes/ZOTIF.csv](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\cdes\ZOTIF.csv). Le resultat doit produire au minimum `MAPE`, `BIAIS` et un `% fiabilite` explicite, reproductible et testable.

Le plan doit rester compatible avec les faits observes:
- [data/cdes/ZOTIF.csv](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\cdes\ZOTIF.csv) est un CSV `;` en `cp1252` avec 17 colonnes metier utiles plus une colonne vide finale.
- [data/prevs](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\prevs) contient 28 snapshots `AG1050_YYYYMMDDHHMMSS.CSV`, sans en-tete, 6 colonnes par ligne.
- Les dates cibles de prevision tombent majoritairement le vendredi, ce qui rend une consolidation hebdomadaire la plus plausible.
- Les previsions couvrent 648 articles, le realise 1 015 articles, avec 560 articles communs; la couverture actuelle du realise par les articles prevus est donc partielle.

## RALPLAN-DR Summary

### Principles

1. Figer d'abord la definition metier du rapprochement avant de calculer des KPI.
2. Separer strictement ingestion, normalisation, rapprochement et calcul de metriques.
3. Preserver la tracabilite de chaque score jusqu'au snapshot, a l'article et a la periode compares.
4. Exclure les cas non comparables du calcul principal mais les compter dans la couverture.
5. Favoriser une premiere version simple, auditable et extensible plutot qu'un moteur multi-regles premature.

### Decision Drivers

1. La definition de la verite terrain: quelle date et quelle quantite representent le realise.
2. La robustesse du rapprochement temporel entre snapshots et realise.
3. L'interpretabilite metier du `% fiabilite`, qui doit etre lisible sans ambiguite.

### Viable Options

#### Option A - Rattachement hebdomadaire par date demandee + `% fiabilite = part des lignes dans tolerance`

Approche:
- realise agrege par `article x semaine` sur `Date livraison demandee`
- quantite reelle de reference = `Qte commande`
- comparaison d'une prevision d'un snapshot contre le realise de la semaine cible
- `% fiabilite` = part des couples compares dont l'erreur absolue relative est inferieure ou egale a un seuil, par defaut 20%

Pros:
- colle au signal observe des dates cibles majoritairement positionnees le vendredi
- limite l'instabilite liee aux glissements intra-semaine
- rend `% fiabilite` plus metier que `100 - MAPE`
- facilite des tableaux de bord par horizon de prevision

Cons:
- suppose que la semaine est bien la granularite business, ce qui reste a valider
- `Date livraison demandee` peut ne pas representer le vrai realise logistique
- la tolerance de `% fiabilite` est un choix de gouvernance, pas une verite mathematique

#### Option B - Score officiel unique, daily en variante atomique

Approche:
- score officiel unique: rapprochement `article x periode` en weekly, `Date livraison demandee`, `Qte commande`
- variantes de sensibilite executees separement, un seul parametre change a la fois: `bucket`, ou `actual_date_field`, ou `actual_qty_field`, ou `reliability_tolerance`
- `% fiabilite` officiel = part des couples comparables dans la tolerance; `100 - MAPE` n'est pas utilise comme KPI officiel

Pros:
- isole l'effet reel de chaque hypothese
- evite les lectures contradictoires entre scenarios composites
- garde un moteur unique de rapprochement et de calcul

Cons:
- demande plus de discipline de parametrage et de restitution
- ne livre pas d'emblee un "deuxieme score officiel" pret pour les comites

#### Option C - Grain enrichi avec dimensions optionnelles `site` / `type`

Approche:
- rapprochement conserve `site` et/ou `type` comme dimensions analytiques optionnelles
- score officiel encore consolide au niveau `article x periode`
- diagnostics secondaires disponibles sur des sous-populations quand la donnee le permet

Pros:
- reduit le risque de compensation artificielle entre sous-populations
- permet de tester rapidement si `site` ou `type` portent du signal
- reste compatible avec une sortie officielle simple

Cons:
- il n'existe pas encore de dimension equivalente dans ZOTIF pour un match strict garanti
- peut ajouter de la complexite sans gain si ces dimensions ne sont pas exploitables cote realise

### Recommendation

Retenir **Option B** comme architecture cible de V1, avec **Option A comme score officiel par defaut**. Autrement dit: un moteur unique, parametrique, avec formules figees, et des scenarios de sensibilite ou un seul axe varie a la fois. Evaluer **Option C** uniquement comme extension diagnostique apres la premiere lecture des donnees rapprochees.

## Implementation Plan

### Step 1 - Figer le contrat de donnees et les hypotheses de comparaison

Creer un document de contrat technique dans le repo qui explicite:
- les schémas lus depuis [data/cdes/ZOTIF.csv](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\cdes\ZOTIF.csv) et [data/prevs](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\prevs)
- les colonnes retenues
- les regles de parsing (`sep=';'`, `encoding='cp1252'`, dates `dd/MM/yyyy` cote ZOTIF, `ddMMyyyy` cote previsions)
- les choix par defaut a exposer comme parametres: `actual_date_field`, `actual_qty_field`, `bucket='week'|'day'`, `reliability_tolerance`

Sortie attendue:
- specification courte des champs et de leurs types
- table des hypotheses par defaut et de leurs alternatives

### Step 2 - Construire la couche d'ingestion / normalisation

Implanter un module Python type:
- `src/eval_prevs/io.py`
- `src/eval_prevs/normalize.py`

Responsabilites:
- lecture des snapshots de previsions avec extraction de `snapshot_date` depuis le nom de fichier
- lecture de ZOTIF en supprimant la colonne vide finale
- normalisation des articles, des quantites et des dates
- emission de DataFrames normalises:
  - `forecast_df(snapshot_date, article, target_date, forecast_qty, site, type, horizon_days)`
  - `actual_df(article, actual_date, requested_date, accepted_date, shipped_date, ordered_qty, delivered_qty, flags...)`

### Step 3 - Construire la couche de rapprochement

Implanter un module type `src/eval_prevs/match.py` qui:
- projette les dates sur la granularite choisie (`day` ou `week-ending-friday`)
- agrege les quantites par `article x periode`
- garde la notion de snapshot pour calculer la fiabilite par horizon
- produit un dataset compare:
  - `snapshot_date`
  - `article`
  - `target_period`
  - `horizon_days`
  - `forecast_qty`
  - `actual_qty`
  - `is_covered`
  - `match_rule`

Regles a inclure en V1:
- dedoublonnage des previsions par somme sur `(snapshot_date, article, target_period)` si doublon
- exclusion du calcul principal quand `actual_qty <= 0` pour MAPE, mais comptage dans les stats de couverture
- journalisation du nombre de lignes exclues par raison

### Step 4 - Calculer les KPI et sorties analytiques

Implanter `src/eval_prevs/metrics.py` avec:
- `MAPE = mean(abs(forecast - actual) / actual)` sur perimetre comparable
- `BIAIS = sum(forecast - actual) / sum(actual)` et/ou version unitaire moyenne selon le besoin du reporting
- `% fiabilite` principal = part des lignes telles que `abs(forecast - actual) / actual <= tolerance`

Produire au minimum:
- un score global
- un score par article
- un score par horizon de prevision
- un score par snapshot
- une table de couverture: articles prevus, articles compares, lignes exclues, realise hors couverture

### Step 5 - Exposer un runner reproducible

Ajouter un point d'entree type `scripts/run_reliability.py` ou `python -m eval_prevs.run` avec arguments:
- `--forecast-dir`
- `--actual-file`
- `--actual-date-field`
- `--actual-qty-field`
- `--bucket`
- `--reliability-tolerance`
- `--output-dir`

Sorties:
- `comparison.parquet` ou `comparison.csv`
- `metrics_global.csv`
- `metrics_by_article.csv`
- `metrics_by_horizon.csv`
- `metrics_by_snapshot.csv`
- `quality_report.json`

### Step 6 - Verrouiller les tests et la validation metier

Ajouter des tests sous `tests/`:
- tests unitaires de parsing et de bucketing
- tests unitaires des formules MAPE/BIAIS/% fiabilite
- test d'integration sur un echantillon controle de quelques lignes de prevision et de ZOTIF
- test de non regression sur le comptage des exclusions et doublons

Ajouter un notebook ou un script d'analyse de sensibilite:
- comparaison `day` vs `week`
- comparaison `Qte commande` vs `Qte totale livree`
- comparaison `Date livraison demandee` vs `Date livraison acceptee`

## Acceptance Criteria

1. Le pipeline lit sans erreur [data/cdes/ZOTIF.csv](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\cdes\ZOTIF.csv) et l'ensemble des fichiers de [data/prevs](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\prevs) avec les bons separateurs, encodages et types de date.
2. Le pipeline extrait `snapshot_date` depuis chaque nom de fichier de prevision et calcule `horizon_days = target_date - snapshot_date`.
3. Les doublons sur `(snapshot_date, article, target_period)` sont traces et consolides de maniere deterministe.
4. Le jeu compare final distingue explicitement `forecast_qty`, `actual_qty`, `target_period`, `horizon_days`, `is_covered`, `match_rule`.
5. `MAPE`, `BIAIS` et `% fiabilite` sont calcules depuis des fonctions pures testees sur des cas simples connus.
6. Le rapport final expose aussi la couverture du rapprochement: part du realise couverte par les articles et periodes comparables.
7. Le systeme permet de rejouer le calcul en changeant uniquement `actual_date_field`, `actual_qty_field`, `bucket` et `reliability_tolerance`.
8. Une vue de sensibilite compare au minimum le choix officiel hebdomadaire et une variante quotidienne.

## Concrete Verification Steps

1. Verifier sur un echantillon minimal que `11011116 / 07112025 / 150` dans une prevision est parse en `article='11011116'`, `target_date='2025-11-07'`, `forecast_qty=150.0`.
2. Verifier que la colonne vide finale de [data/cdes/ZOTIF.csv](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\cdes\ZOTIF.csv) est supprimee sans perdre `OTIF?`.
3. Verifier qu'une paire `forecast=120`, `actual=100` renvoie `APE=20%`, contribution biais `+20%` au niveau unitaire, et `fiable=true` si tolerance `20%`.
4. Verifier qu'une ligne avec `actual_qty=0` est exclue du MAPE mais compte dans `quality_report.json` avec raison `zero_actual`.
5. Verifier que le nombre de snapshots lus est exactement 28 sur l'etat actuel de [data/prevs](c:\Users\bledoua\OneDrive - Aldes Aeraulique\Documents\Dev\eval-prevs\data\prevs).
6. Verifier que la sortie par horizon permet au minimum de comparer `<=30 jours`, `31-90 jours`, `>90 jours` ou un decoupage equivalent documente.
7. Verifier qu'un rerun en `bucket=day` produit des resultats differents mais structurellement comparables a `bucket=week`.

## Risks And Mitigations

- Risque: la mauvaise date metier est choisie comme reference.
  Mitigation: parametrer le champ de date et produire une analyse de sensibilite sur au moins deux variantes.

- Risque: le `% fiabilite` est interprete differemment par les metiers.
  Mitigation: livrer une definition explicite, testee, avec seuil nomme et configurable; ne pas utiliser `100 - MAPE` comme score officiel.

- Risque: une part importante du realise reste non comparable.
  Mitigation: exposer la couverture comme KPI de qualite separe, ne pas noyer cette perte dans les scores de precision.

- Risque: les glissements de date rendent le rapprochement journalier trompeur.
  Mitigation: faire du weekly le mode par defaut et documenter la vue de sensibilite en journalier.

## ADR

### Decision

Construire une V1 Python auditable avec rapprochement officiel **hebdomadaire par article**, `Date livraison demandee` et `Qte commande` comme references par defaut, et `% fiabilite` defini comme **part des previsions dans une bande de tolerance configurable**. Ajouter en sortie une vue de sensibilite quotidienne pour tester les hypothèses.

### Drivers

- Les snapshots de previsions ont un signal temporel majoritairement hebdomadaire.
- Les definitions metier de date/quantite de reference ne sont pas encore figees.
- Le score doit etre interpretable et defendable en revue metier.

### Alternatives Considered

- Daily + `Date livraison acceptee` + `Qte totale livree` + `% fiabilite = 100 - MAPE`
- Weekly officiel uniquement, sans vue de sensibilite

### Why Chosen

Le weekly par defaut reduit le bruit de rapprochement et respecte mieux la structure observee des previsions. La definition par tolerance du `% fiabilite` separe correctement un KPI de conformite d'un KPI d'erreur. La vue de sensibilite evite de figer trop tot une convention potentiellement contestable.

### Consequences

- Il faudra documenter clairement la convention de semaine retenue.
- Les tableaux de bord devront afficher precision et couverture cote a cote.
- Une petite complexite supplementaire est acceptee pour derisquer la validation metier.

### Follow-ups

1. Valider metierement la date de reference et la quantite de reference.
2. Fixer la tolerance officielle du `% fiabilite` par famille d'usage si necessaire.
3. Determiner si certains filtres de perimetre doivent etre appliques: type commande, pays, client, article.

## Available Agent Types Roster

- `planner`: structuration et sequencing du chantier
- `architect`: validation du design des modules et des interfaces
- `critic`: revue de coherence et de testabilite
- `researcher`: verification documentaire Python/pandas si besoin
- `executor`: implementation du pipeline Python
- `test-engineer`: jeux de tests et verification des formules
- `verifier`: preuve finale sur outputs et coverage

## Follow-up Staffing Guidance

### Ralph path

- `executor` en `high`: construit le package Python, le CLI et les sorties.
- `test-engineer` en `medium`: ecrit les tests unitaires/integration et les cas limites.
- `verifier` en `medium`: rejoue sur les vraies donnees et valide les artefacts.

### Team path

- Worker 1 `executor` `high`: ingestion et normalisation.
- Worker 2 `executor` `high`: rapprochement et calcul des metriques.
- Worker 3 `test-engineer` `medium`: tests + echantillons de reference.
- Leader `architect`/`planner` `medium`: integre, arbitre les interfaces et pilote la verification.

## Launch Hints

### Ralph

`$ralph implementer le plan .omx/plans/ralplan-fiabilite-prevs-20260409.md`

### Team

`$team implementer le plan .omx/plans/ralplan-fiabilite-prevs-20260409.md`

ou

`omx team start --plan .omx/plans/ralplan-fiabilite-prevs-20260409.md`

## Team Verification Path

Avant cloture, l'equipe doit prouver:
- que les 28 snapshots sont lus
- que le dataset compare est reproductible
- que les formules de KPI passent sur cas tests simples
- que la couverture et les exclusions sont visibles dans les sorties

Apres handoff, Ralph ou le verificateur final doit:
- rerun le pipeline sur tout `data/`
- comparer les vues `week` et `day`
- confirmer que les sorties sont suffisantes pour une revue metier

## Changelog

- Version initiale redigee a partir de l'observation des fichiers `data/` et des inconnues metier explicites.
