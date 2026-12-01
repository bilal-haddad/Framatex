# Mission finale — suivi d’exécution

## 1 décembre 2026 — initialisation

- Branche créée : `integration/final-framatex-release-candidate`, depuis `107c24b8ad1e61a6277b1a0529b2d547c9755db0`.
- Références distantes vérifiées : Bilal `f6ca75a90127cf2beee7226282693b98691b9084`, Rudolf `071bde2f181a1e250ab776dd6eb55f284e2a2e7c`, `main` intact.
- L’arbre de travail était propre ; aucune donnée locale ou configuration `.env` n’a été modifiée.
- Les rapports de consolidation ont été relus comme baseline, sans rejouer inutilement les développements déjà livrés.

## Lots

| Lot | État | Commit | Preuves |
|---|---|---|---|
| Audit ciblé et décision d’architecture | Terminé | `df02e92` | ce document, `FINAL_TECHNICAL_DECISIONS.md` |
| OCR hybride et validation Paddle | Terminé sous condition | prochain commit | `FINAL_HYBRID_INTELLIGENCE_REPORT.md`, benchmark JSON |
| Synchronisation métier et concurrence | Terminé pour la fiche | prochain commit | 409 stale revision, `FINAL_SYNCHRONIZATION_REPORT.md` |
| Performance et sécurité | Rejoué, limite confirmée | ce lot | `FINAL_PERFORMANCE_REPORT.md`, rapports JSON de charge |
| Pré-recette et livraison | En cours | — | matrice, plan d’acceptation, SHA publié |

## Résultats du lot intelligence/synchronisation

- PaddleOCR réel : fixture 16/16 tokens, 2,708 s d’inférence CPU, RSS 972 MiB.
- Tesseract : même fixture 16/16 tokens, 0,982 s, RSS 67 MiB.
- PP-StructureV3 : initialisation réussie, inférence CPU bloquée par incompatibilité oneDNN documentée.
- 28 tests ciblés Python verts ; syntaxe JS et compilation Python vertes.
- La fiche commande protège maintenant les modifications simultanées par révision + verrou de ligne.

## Validation globale du 1 décembre 2026

- Suite Python finale : **310 passed**, 2 avertissements de dépréciation connus.
- Suites JavaScript : **23/23**, syntaxe de tous les scripts statiques valide.
- Chromium/API release candidate : **139/139**, 277 secondes, captures candidate versionnées.
- Charge candidate (4 workers, PostgreSQL isolé) : 10 utilisateurs **0 erreur**, 25 **0 erreur**, 50 **0 erreur mais p95 36,9 s**, 100 **0,5 % d’erreurs et p95 37,9 s**. Le garde-fou arrête le run multi-palier à 50 ; le palier 100 a été rejoué isolément.
- Le palier 100 demeure un NO-GO production ; aucune optimisation artificielle n’a été revendiquée.

Chaque lot sera commité séparément. Un résultat non exécuté restera explicitement marqué non testé ou bloqué.
