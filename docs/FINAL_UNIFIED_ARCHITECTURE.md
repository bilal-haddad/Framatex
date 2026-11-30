# Architecture unifiée finale

## Vue d’ensemble

FRAMATEX reste une application FastAPI/PostgreSQL avec une interface JavaScript sans compilation. La consolidation conserve le socle Bilal et ajoute les modules Rudolf derrière les mêmes contrôles de session et d’habilitation.

```text
Navigateur Client / Interne
        │ HTTPS/local
        ▼
FastAPI ── habilitations centralisées ── PostgreSQL 17
  │              │                         │
  │              ├─ commandes/documents   ├─ données métier
  │              ├─ mémoire proactive     ├─ notifications/outbox
  │              └─ chatbot/citations     └─ passages OCR + files durables
  │
  ├─ stockage local privé (défaut) ou Supabase privé (option explicite)
  ├─ worker email indépendant
  └─ worker OCR/indexation indépendant (Tesseract; Paddle facultatif)
```

## Décisions structurantes

- PostgreSQL est le moteur unique. SQLite n’est conservé que pour importer une ancienne copie.
- Le schéma PostgreSQL local existant n’est jamais remplacé implicitement. `FRAMATEX_DB_SCHEMA` ne sert qu’à une installation neuve isolée.
- Le web, l’email et l’OCR sont des processus distincts. `scripts/start_windows.cmd` supervise le web et les workers activés.
- `FRAMATEX_OCR_PYTHON` permet d’exécuter Paddle dans un environnement virtuel séparé.
- La recherche lexicale reste disponible sans embeddings. Le worker enregistre passage, page/feuille, version et méthode d’extraction.
- Gemini est facultatif. Il ne produit qu’un plan Pydantic borné ; aucun SQL libre n’est exécuté. Le repli local reste fonctionnel.
- Le chatbot métier et l’assistant de navigation restent deux expériences distinctes dans la barre latérale.
- L’historique email n’est exposé au chatbot qu’aux administrateurs de la messagerie. « Accepté SMTP » n’est jamais présenté comme « reçu ».
- La V3 du classificateur reste au laboratoire : son panel externe documenté aboutit à 41 abstentions sur 41.

## Migrations

Le chemin final est `0019 → 0020 → 0021 → 0022 → 0023 → 0022_preventive_alerts → 0024`. `0024` complète de façon idempotente les objets absents et amorce la file d’indexation. Les trois origines réellement testées sont : base neuve, Bilal `0023`, Rudolf `0023`.

## Déploiement

- Windows local : PostgreSQL natif, stockage local, web et workers supervisés.
- Linux : même architecture, processus gérés par le service de l’hébergeur.
- Vercel : web stateless seulement, avec stockage objet et schéma privé explicites. Les workers persistants doivent être hébergés ailleurs.
- Supabase : PostgreSQL et bucket privé facultatifs ; aucune bascule automatique des fichiers locaux.
