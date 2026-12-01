# QA finale — suivi d'exécution

Branche : `fix/final-platform-quality-assurance`  
Base : `integration/final-framatex-release-candidate` à `71a0a6deac254540b8514c62d8d8169ca1836cda`

## Inventaire initial

- 104 modules Python dans `app/`.
- 249 décorateurs de routes API recensés.
- 48 fichiers HTML/JavaScript sous `static/`.
- 7 migrations Alembic PostgreSQL.
- 44 fichiers de tests Python et 23 suites JavaScript.
- Workers détectés : indexation documentaire, outbox email, supervision Windows et OCR isolé.

## Lots

| Lot | État | Preuve | Commit |
|---|---|---|---|
| Inventaire et matrice de couverture | Terminé | `QA_FEATURE_COVERAGE.md`, `FINAL_FEATURE_TEST_MATRIX.md` | `ba2ff65` |
| Régression PostgreSQL/extensions | Déjà validée sur la base | `POSTGRESQL_EXTENSION_FIX_REPORT.md`, Actions 46563433270 | — |
| Suites Python, migrations et JavaScript | Terminé | 311 Python, 23 JS, migrations 3/3 | — |
| Parcours Chromium complet | Terminé | 139/139 en 285 s après optimisation, captures QA | — |
| Recettes spécialisées | Terminé | accès 15/15, suppression 5/5, mémoire 13/13, mail 11/11, assistant 7/7, visuels 4/4 | — |
| Charge et résilience | Terminé avec limite | amélioration p95 50 ; 100 NO-GO ; soutenue 25/60 s sans erreur | `fbd322b` |
| Rapport final et livraison | En cours | `FINAL_QA_REPORT.md`, `FINAL_FEATURE_TEST_MATRIX.md`, `FINAL_BUG_REGISTER.md` | — |

Les résultats « non testé » resteront explicitement distingués des résultats réussis.
