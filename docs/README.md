# Documentation FRAMATEX — index

Le dossier `docs/` contient plus de 80 rapports accumulés au fil des lots. Cette page désigne les
documents **de référence** à lire en premier. Les autres sont conservés comme historique : en cas de
contradiction, le document de référence l'emporte.

## Documents de référence

| Sujet | Document |
|---|---|
| Architecture actuelle | [FINAL_UNIFIED_ARCHITECTURE.md](FINAL_UNIFIED_ARCHITECTURE.md) |
| Installation Windows (poste pilote) | [FINAL_WINDOWS_INSTALLATION.md](FINAL_WINDOWS_INSTALLATION.md), dépannage : [WINDOWS_LOCAL.md](WINDOWS_LOCAL.md) |
| Première installation web (`/setup`) | [FIRST_INSTALL.md](FIRST_INSTALL.md) |
| Sauvegarde, vérification, restauration | [BACKUP_RESTORE_LOCAL.md](BACKUP_RESTORE_LOCAL.md) |
| Recette mobile, QR et « Intégrité de la version » | [MOBILE_QR_ORDER_PASSPORT.md](MOBILE_QR_ORDER_PASSPORT.md) |
| **Accès ordinateur + iPhone (Wi-Fi privé, HTTPS, `framatex.local`)** | [MOBILE_ACCESS.md](MOBILE_ACCESS.md) |
| Nom local lisible : étude | [LOCAL_NAME.md](LOCAL_NAME.md) |
| Options de production (non décidées) | [PRODUCTION_ARCHITECTURE.md](PRODUCTION_ARCHITECTURE.md) |
| Email (Windows, dépannage) | [EMAIL_CONFIGURATION_WINDOWS.md](EMAIL_CONFIGURATION_WINDOWS.md), [EMAIL_TROUBLESHOOTING.md](EMAIL_TROUBLESHOOTING.md) |
| Workflow Client | [CLIENT_WORKFLOW.md](CLIENT_WORKFLOW.md) |
| Gestion des accès | [ACCESS_MANAGEMENT_REPORT.md](ACCESS_MANAGEMENT_REPORT.md) |
| Consolidation stable | [FINAL_STABLE_CONSOLIDATION_REPORT.md](FINAL_STABLE_CONSOLIDATION_REPORT.md) |
| Accès mobile et nettoyage de l'interface (ce lot) | [MOBILE_PROFESSIONAL_CLEANUP_REPORT.md](MOBILE_PROFESSIONAL_CLEANUP_REPORT.md) |

## Recettes automatisées

- Tests unitaires et d'API : `python -m pytest -q tests` (PostgreSQL de test via `DATABASE_URL`).
- Recettes navigateur sur backend réel : `scripts/validate_*.py`, `scripts/qa_platform_review.py`.
  Chaque recette crée puis supprime sa propre base (`FRAMATEX_RECETTE_DATABASE_URL`).
- Intégration continue gratuite : `.github/workflows/ui-recettes.yml` (PostgreSQL 17 en service, Chromium).

## Historique (ne pas suivre sans vérifier)

- `FINAL_*`, `*_PROGRESS.md`, `*_REPORT.md` antérieurs : comptes rendus de lots successifs. Certains
  décrivent des états dépassés (SQLite, noms d'écrans, scripts renommés).
- `VERSION_0.*.md` et `RECETTE_*.md` à la racine : notes de version historiques.
- Dossiers `*-captures/` : captures de recettes passées, non régénérées.

## Hors périmètre technique actuel

Hébergement définitif, nom de domaine, HTTPS définitif, service Windows permanent, formalités CNDP
(loi 09-08) et intégration ORLI sur données réelles : décisions et autorisations de FRAMATEX, non
traitées par ces documents.
