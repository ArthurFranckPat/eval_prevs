Task statement
- Comprendre la structure des données sous `data/` et préparer un plan pour construire un algo Python de calcul de fiabilité des prévisions avec au minimum `MAPE`, `BIAIS` et `% fiabilité`.

Desired outcome
- Définir une stratégie de lecture/normalisation des fichiers.
- Déterminer les clés de rapprochement entre prévisions et réalisé.
- Fixer une méthode de calcul des métriques et les sorties attendues.
- Préparer un plan d'implémentation Python testable.

Known facts / evidence
- `data/cdes/ZOTIF.csv` est un CSV délimité par `;`, encodé `cp1252`, avec 7 318 lignes de données.
- `ZOTIF.csv` contient 17 colonnes métier utiles plus une colonne vide finale.
- Colonnes observées : commande, article, quantités, dates commande/livraison/expédition, flags `In Full?`, `On Time?`, `OTIF?`.
- `data/prevs/` contient 28 snapshots nommés `AG1050_YYYYMMDDHHMMSS.CSV`.
- Les fichiers de prévision sont des fichiers `;` sans en-tête, 6 colonnes par ligne, 165 680 lignes au total.
- Structure observée d'une ligne prévision : `type`, `site`, `article`, `date_cible`, `quantite`, `article_zero_pad`.
- La fenêtre des snapshots de prévision va de `2025-09-07` à `2026-04-05`.
- Les dates cibles prévues vont de `2025-09-15` à `2027-03-19`.
- La majorité des dates cibles de prévision tombent le vendredi, ce qui suggère une granularité hebdomadaire.
- Les horizons de prévision observés vont de 2 à 365 jours, avec une médiane autour de 200 jours.
- 648 articles distincts apparaissent dans les prévisions, 1 015 dans `ZOTIF.csv`, avec 560 articles communs.
- En nombre de lignes, les articles couverts par les prévisions représentent environ 64.07% des lignes de `ZOTIF.csv`.
- Les clés `(snapshot, article, date_cible)` sont quasi uniques dans les prévisions : 24 doublons seulement, avec un maximum de 2 lignes par clé.

Constraints
- Le dépôt ne contient actuellement que des données, pas encore d'implémentation Python.
- L'environnement ne dispose pas de `python` directement, mais `py -3` fonctionne.
- Les champs accentués et l'encodage ANSI de `ZOTIF.csv` devront être gérés explicitement.
- Le calcul doit rester robuste aux lignes dupliquées et aux articles non couverts par les prévisions.

Unknowns / open questions
- Quelle date métier doit servir de référence pour le réalisé : `Date livraison demandée`, `Date livraison acceptée`, `Date expédition demandée`, ou une autre ?
- `% fiabilité` doit-il signifier `100 - MAPE`, une part de lignes dans une bande de tolérance, ou une autre définition métier ?
- Le rapprochement doit-il se faire à la journée exacte, à la semaine, ou sur une autre agrégation temporelle ?
- Le réalisé doit-il être mesuré sur `Qté commande`, `Qté totale livrée`, ou une autre quantité ?
- Faut-il limiter le périmètre à certains types de commandes, pays, clients ou articles ?

Likely codebase touchpoints
- `data/cdes/ZOTIF.csv`
- `data/prevs/*.CSV`
- futur module Python de chargement/normalisation des données
- futur module Python de calcul des métriques et d'export des résultats
