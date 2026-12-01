# Progression QA performance et OCR

Branche : `fix/final-performance-ocr-stability`
Base : `6bdf0d837e2892a4e0a4b776182f473aedebd867`

## Lot 1 — dashboard mensuel (implémenté)

- Filtrage des commandes par mois/année dans PostgreSQL avant calcul des synthèses.
- Sélecteur de période dans l'interface existante.
- Rubrique dédiée aux commandes antérieures encore actives, bloquées ou à traiter.
- Index additifs sur les dates de commande et les jointures d'habilitation (migration 0025).
- Les règles d'accès serveur restent inchangées ; aucune ligne historique n'est supprimée.

## Lot 2 — profilage et charge (exécuté)

Les plans `EXPLAIN (ANALYZE, BUFFERS)` utilisent l'index `ix_launches_created_at_status`.
Le profilage intra-requête est passé de 519 à 79 instructions SQL sur 30 commandes.
Les paliers finaux 10/25/50 sont sans erreur ; le palier 100 est volontairement
arrêté par le garde-fou avec 162 erreurs de connexion. Les résultats bruts sont
dans `docs/evidence/final-qa/load-final-10-25-50.json` et `load-final-100.json`.
La capacité démontrée reste limitée à 50 utilisateurs sur la machine de recette.
La charge soutenue de 300 secondes à 25 utilisateurs a produit 5 730 requêtes,
0 erreur, p95 5 743 ms et 0 doublon (`load-final-sustained-25-300.json`).

## Lot 3 — OCR indépendant (exécuté)

Reproduire l'erreur PP-StructureV3/oneDNN dans l'environnement OCR séparé, comparer
Tesseract et PaddleOCR classique sur les formats de recette, puis documenter la décision
d'activation ou de repli sans modifier l'environnement principal.

## Lot 4 — non-régression et publication (exécuté)

Suites Python, JavaScript, Chromium/API, migrations, habilitations, mémoire métier,
messagerie, assistant, sécurité, captures et workflow GitHub Actions.
