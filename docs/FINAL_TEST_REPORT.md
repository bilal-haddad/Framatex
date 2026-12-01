# Rapport final de tests

Date : 30 novembre 2026. Toutes les données étaient fictives et toutes les bases PostgreSQL étaient jetables.

## Résultats exécutés

| Suite | Résultat |
|---|---:|
| Python `pytest tests` | **311 réussis**, 0 échec |
| JavaScript (23 fichiers CJS + syntaxe de tous les scripts) | **23/23**, 0 échec |
| Migration neuve / Bilal 0023 / Rudolf 0023 | **3/3**, tête `0024`, ligne sentinelle conservée |
| Recette globale API + Chromium | **139/139** |
| Scénario Costume technicien bleu | **7/7** |
| Mémoire proactive Chromium | **13/13** |
| Messagerie Chromium en simulation | **11/11** |
| Chatbot/assistant Chromium | **7/7** |
| Cinématique 3D | **4/4** |

La recette globale couvre de vrais clics, saisies et dépôts à 1920, 1440, 1024, 820 et 390 px. Elle valide notamment Client A/B, création atomique du Dossier Jaune, 22 exigences, quatre sous-dossiers, versions, doublon d’email, suppression/restauration, OCR, PDF scanné, Excel, EML, recherche, QR, audit, persistance et réponses 401/403/404/500 bornées.

## Migrations et reprise

`scripts/verify_final_migration_paths.py` a créé trois schémas isolés. Chaque chemin a été migré deux fois vers `0024`; les données sentinelles sont restées présentes. Un `pg_dump` binaire de la base de recette a été restauré dans une base neuve : 4 utilisateurs, 2 commandes et la révision `0024` ont été retrouvés avant suppression de la base de restauration.

## Navigateur et preuves

Les captures retenues sont dans `docs/evidence/final-unified/`. Chromium 154 a réellement rendu les scènes Three.js; les images avant/après avaient des empreintes différentes. À 390 px, les alternatives statiques sont utilisées.

## Tests externes non exécutés

- Gemini réel : **non testé**, aucune clé ni autorisation de transmettre des données à un fournisseur externe.
- SMTP réel/test_real : **non testé**, aucun secret SMTP ni destinataire autorisé disponible. Simulation, erreurs, quotas, idempotence et reprise ont été testés.
- Windows natif : **non exécuté** dans cet environnement Linux. Les scripts PowerShell et le superviseur ont été testés par les suites; la validation finale sur le poste Windows reste obligatoire.
- PaddleOCR : **non installé dans l’environnement principal**, mais installé et exécuté dans le venv OCR séparé ; Tesseract et l’OCR scanné restent validés par défaut.

## Release candidate — compléments du 1 décembre 2026

- Benchmark hybride sur fixture isolé : Tesseract et PaddleOCR **16/16 tokens**, champs quantité/montant/client retrouvés ; 28 tests Python ciblés verts.
- Concurrence fiche commande : révision obsolète refusée en **409**, sans écrasement silencieux.
- PP-StructureV3 : initialisation réelle réussie ; inférence CPU bloquée par incompatibilité oneDNN documentée, donc non validée.
- Release candidate Chromium/API : **139/139**, 277 s, mêmes clics, saisies, dépôts, parcours Client A/B, responsive 1920/1440/1024/820/390 et résilience 401/403/404/500.
- Correctif extensions PostgreSQL : migrations fraîche/Bilal 0023/Rudolf 0023 **3/3**, wrapper `framatex_unaccent` validé avec schéma privé et extensions historiques hors `public`.
