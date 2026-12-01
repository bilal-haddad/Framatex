# Rapport final QA — stabilisation plateforme

Date : 1 décembre 2026
Branche : `fix/final-platform-quality-assurance`
Base : `integration/final-framatex-release-candidate` (`71a0a6deac254540b8514c62d8d8169ca1836cda`)

## Périmètre mesuré

L'inventaire recense 104 modules Python, 249 décorateurs de routes API, 48 fichiers HTML/JavaScript, 7 migrations Alembic, 44 fichiers de tests Python, 23 suites CJS et les workers d'indexation, OCR isolé, outbox email et supervision Windows. La matrice fonctionnelle comporte 12 domaines ; elle distingue le code présent, l'automatisation existante et la validation réellement exécutée.

## Résultats

| Validation | Résultat | Preuve |
|---|---:|---|
| Python PostgreSQL | **311 pass**, 2 avertissements connus | commande `pytest -q tests` |
| JavaScript | **23/23**, syntaxe statique valide | suites `tests/*.cjs` |
| Migrations PostgreSQL | **3/3** chemins (neuve, Bilal 0023, Rudolf 0023) | `verify_final_migration_paths.py` |
| Smoke PostgreSQL | OK : pages, login, recherche et révision 0024 | `test_postgres_smoke.py` |
| Chromium/API global | **139/139** en 285 s | `demo-results-after.json`, captures QA |
| Habilitations | **15/15** | recette spécialisée |
| Suppression/corbeille | **5/5** | recette spécialisée |
| Mémoire métier | **13/13** | recette spécialisée |
| Messagerie simulée | **11/11** | recette spécialisée |
| Chatbot/assistant | **7/7** | recette spécialisée |
| Three.js/tissu/carrousel | **4/4** | recette spécialisée |

Les contrôles Chromium ont utilisé de vrais clics, saisies, dépôts et navigations à 1920, 1440, 1024, 820 et 390 px. Les données étaient fictives et les bases jetables.

## Bugs et corrections

- QA-001 (P0) : installation `unaccent` dans le schéma privé puis appel `public.unaccent`. Corrigé dans les migrations 0020/0022/0024 et couvert par PostgreSQL multi-schémas.
- Optimisation P1 : le dashboard recalculait le rapport de cohérence pour le résumé puis pour les priorités. Le résultat est partagé pendant la requête ; le p95 du palier 50 est passé de 39 606 ms à 24 651 ms sans changement de droits.
- Aucun nouveau bug fonctionnel confirmé dans les parcours exécutés.

## Limites ouvertes

- Le palier 100 utilisateurs reste **NO-GO** : saturation du dashboard et erreurs concurrentes (104/1 800 dans le rejeu après optimisation). La charge soutenue de 25 utilisateurs pendant 60 s est passée à 0 erreur.
- PP-StructureV3 initialise son pipeline mais l'inférence CPU échoue sur l'incompatibilité oneDNN documentée ; le worker web conserve le repli Tesseract/PaddleOCR isolé.
- SMTP réel, Gemini réel et démarrage Windows natif ne sont pas exécutés dans cet environnement : secrets/autorisation et poste Windows absents. Les simulations et recettes déterministes sont vertes.

## Verdict

**GO pour recette fonctionnelle et démonstration contrôlée. GO conditionnel pour pilote petite équipe. NO-GO production à 100 utilisateurs et sans validation Windows/SMTP/Gemini autorisée.**
