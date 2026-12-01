# Registre des bugs QA

| ID | Priorité | Symptôme | Cause | Correction | Statut | Preuve |
|---|---|---|---|---|---|---|
| QA-001 | P0 | `UndefinedObject: text search dictionary "public.unaccent" does not exist` en CI | Extension installée dans le schéma privé du `search_path`, wrapper codé en dur sur `public` | Installation explicite et qualification dynamique du schéma dans les migrations 0020/0022/0024 | Corrigé avant cette mission | Actions 46563425998/46563433270 |

Aucun autre bug confirmé n'est encore enregistré dans cette branche. Les limites de performance et de disponibilité des secrets ne sont pas classées comme bugs sans reproduction nouvelle.
