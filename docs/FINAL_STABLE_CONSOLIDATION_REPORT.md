# FRAMATEX — Rapport de consolidation finale stable

## Sources intégrées

- Codex : `fix/codex-final-intelligence-performance`, commit
  `64e030c966bffd888d6c84b8f1c1f97dad400a7c`.
- Claude : `fix/claude-industrial-stability`, commit
  `1e4bfb74452a44c41715ea5fbcc4b9fcc6e0bbab`.
- Branche publiée : `integration/framatex-final-stable`.

La fusion a été réalisée sans conflit et sans modification de `main`, `.env`
ou d’une base existante.

## Recettes et tests réels

La recette Chromium de Claude a été vérifiée avant fusion : run
`47947759343` au vert. Elle valide le passeport QR mobile, l’espace Client et
son isolation, les habilitations, la messagerie en simulation et la revue
fonctionnelle complète avec captures.

Après fusion :

- GitHub Actions Python/PostgreSQL/JavaScript : run `47948929859` au vert,
  **339 tests Python réussis**, migration neuve/répétable réussie et rendu
  JavaScript réussi.
- GitHub Actions Chromium : run `47948929929` au vert. Les étapes QR mobile,
  Client, habilitations, messagerie simulée, revue fonctionnelle et artefacts
  de captures sont réussies.
- Tests locaux supplémentaires : corpus FAQ, syntaxe Python, tous les tests
  `.cjs`, vérification syntaxique de tous les fichiers `static/*.js` et
  `git diff --check` réussis.

Les tests de charge p50/p95/p99 n’ont pas été exécutés dans ce conteneur : les
scripts gratuits sont disponibles (`scripts/load_test_platform.py`), mais
aucune base PostgreSQL de charge isolée n’était disponible localement. Aucun
gain de charge non mesuré n’est donc annoncé.

## Fonctionnalités vérifiées

Le passeport QR reste une URL stable sans secret, avec authentification et
contrôle serveur. La navigation mobile, `framatex.local` facultatif, les
sauvegardes locales, PostgreSQL, OCR/classification, habilitations, mémoire
métier, FAQ intelligente et chatbot métier sont conservés. La FAQ utilise le
local par défaut et s’abstient lorsqu’une preuve suffisante manque ; Gemini
reste facultatif et ne reçoit que des passages préalablement filtrés.

## Limites restantes

- Un téléphone physique et le pare-feu Windows doivent être testés sur le PC
  réel ; la CI valide le backend et Chromium, pas le Wi-Fi de l’utilisateur.
- Les envois réels, Gemini distant et ORLI réel ne sont pas testés ni activés.
- Les performances de charge doivent être mesurées dans une base de recette
  dédiée avant toute affirmation industrielle.

## Démarrage Windows local

Depuis PowerShell à la racine du dépôt :

```powershell
.\scripts\start_windows.cmd
```

Pour une recette mobile isolée et fictive :

```powershell
.\scripts\start_mobile_test.cmd -Demo
```

Le lanceur affiche l’adresse IPv4 privée et le port à ouvrir sur le téléphone.
Le téléphone doit être sur le même Wi-Fi privé. Ouvrir l’adresse affichée,
se connecter, puis scanner le QR du Dossier Jaune. Pour le nom local facultatif,
consulter `docs/LOCAL_NAME.md` et utiliser `framatex.local` uniquement si la
résolution mDNS est disponible sur le réseau.
