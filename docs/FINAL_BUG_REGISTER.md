# Registre final des bugs QA

| ID | Priorité | Symptôme | Cause racine | Correction | Statut |
|---|---|---|---|---|---|
| QA-001 | P0 | CI : `public.unaccent` absent sur création de `framatex_unaccent` | `CREATE EXTENSION` suivait le `search_path` privé | Schéma explicite, catalogue et qualification dynamique dans 0020/0022/0024 | ✅ corrigé, Actions vertes |
| QA-002 | P1 | p95 et erreurs à 100 utilisateurs | dashboard coûteux, agrégations et parcours N+1 sous forte concurrence | filtrage mensuel PostgreSQL, index 0025, préchargement groupé (519 → 79 SQL sur le profilage) | ⚠ amélioré mais ouvert, NO-GO à 100 |
| QA-003 | P1 | PP-StructureV3 CPU échoue dans oneDNN | incompatibilité PaddlePaddle 3.3.1/PaddleX 3.4.3/PIR sur CPU | reproduction versionnée, pipeline laissé désactivé, Tesseract/PaddleOCR classique conservés comme replis | ⚠ expérimental, aucun faux PASS |

### Non-bugs / limites documentées

- PP-StructureV3 : incompatibilité CPU oneDNN reproductible, fonctionnalité volontairement non activée.
- SMTP et Gemini réels : non testés faute de secret/autorisation, simulation validée.
- Windows natif : poste Windows indisponible ; procédure reproductible fournie.

Aucun bug fonctionnel P0/P1 confirmé par les recettes Chromium spécialisées ne reste sans correction ou justification.
