# Correctif des extensions PostgreSQL — Release Candidate

## Cause racine

La CI configure `FRAMATEX_DB_SCHEMA=framatex_tests`. Le hook de connexion place
donc ce schéma avant `public` dans `search_path`. Dans la révision Alembic 0020,
`CREATE EXTENSION IF NOT EXISTS unaccent` ne précisait pas de schéma : sur une
base neuve, PostgreSQL installait l'extension dans le schéma privé. La fonction
qui suivait appelait pourtant `public.unaccent` et le dictionnaire
`public.unaccent`, ce qui provoquait `UndefinedObject` pendant la création du
wrapper `framatex_unaccent`.

## Correction

- 0020 installe explicitement les nouvelles extensions `unaccent` et `pg_trgm`
  dans `public`.
- 0020 lit le schéma réellement associé à une extension déjà présente et
  génère le wrapper avec le nom qualifié du dictionnaire. Une installation
  historique dans un schéma privé n'est ni déplacée ni supprimée.
- Le wrapper fixe son `search_path` vers le schéma de l'extension et
  `pg_catalog`, tout en restant `IMMUTABLE`, `STRICT` et `PARALLEL SAFE`.
- 0022 et 0024 appliquent la même règle pour `pg_trgm` et qualifient
  `gin_trgm_ops`, y compris lorsqu'une sauvegarde existante contient
  l'extension dans un autre schéma.

## Compatibilité et sécurité

La correction est transactionnelle, idempotente et compatible avec PostgreSQL
17 sous Windows, Linux et GitHub Actions. Elle ne supprime aucune extension,
table, ligne ou donnée documentaire et ne modifie pas les règles
d'authentification. `vector` reste optionnel et n'est pas activé implicitement.

## Vérifications

- Migration fraîche avec schéma privé : 0024 atteint, sentinelle conservée.
- Parcours Bilal 0023 et Rudolf 0023 : 0024 atteint, sentinelles conservées.
- Base de test avec `unaccent` et `pg_trgm` préinstallés dans
  `legacy_extensions` : migration réussie et `framatex_unaccent('Été') = 'Ete'`.
- Test de régression : `tests/test_postgresql_extensions.py`.

Les résultats complets des suites après publication sont consignés dans
`docs/FINAL_TEST_REPORT.md`.
