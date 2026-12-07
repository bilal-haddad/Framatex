# Rapport — intelligence et performances finales

## Branche

Travail basé sur `feat/intelligent-faq-rag`, sur la branche
`fix/codex-final-intelligence-performance`. Aucun fichier `.env`, compte ou
donnée opérationnelle n’est modifié.

## Améliorations réalisées

- La base FAQ locale passe de 23 à 35 procédures vérifiées. Elle couvre les
  notifications, demandes Client, affectations, contrôles documentaires,
  doublons, corbeille, audit, recherche et espace Client en plus des parcours
  déjà couverts.
- Le classement local expose une complexité (`simple`/`complex`) et reste le
  premier chemin. Les réponses locales sont citées, bornées et disponibles
  sans Gemini.
- Un classement Gemini facultatif est prévu uniquement pour une question
  complexe, avec `FRAMATEX_FAQ_GEMINI_RANKING=1` et les opt-ins Gemini déjà
  existants. Au maximum huit passages déjà filtrés par habilitations sont
  transmis ; Gemini ne peut retourner que leurs identifiants. La réponse,
  l’URL, les droits et les décisions restent locaux.
- Les réponses indiquent si Gemini a été appelé et le nombre de passages/tokens
  estimé, afin de comparer la consommation sans appel payant.
- Le contrôle des partenaires documentaires n’accepte plus une simple
  sous-chaîne (`Atlas` n’est plus automatiquement égal à `Atlas Textile`). Les
  suffixes juridiques usuels sont normalisés et les cas ambigus restent à
  vérifier humainement.
- Migration additive `0026` : index des notes métier par partenaire/état/
  importance, des passages par version/position et des jobs d’indexation par
  état/date. Aucun contenu n’est supprimé ou réécrit.

## Validation

Tests locaux exécutés : corpus FAQ, syntaxe Python, tests JavaScript de rendu,
`git diff --check`. La suite PostgreSQL complète doit être exécutée par GitHub
Actions sur la branche publiée ; aucune donnée confidentielle ni appel Gemini
réel n’a été utilisé ici.

Mesure disponible avant/après : chaque réponse FAQ locale indique
`gemini.called=false`, `retrieved_passages=1` et une estimation de tokens. Les
résultats de charge et latences p50/p95/p99 ne sont pas inventés : ils restent à
mesurer dans une base PostgreSQL de recette dédiée.

## Limites

La génération de texte Gemini n’est pas nécessaire aux questions simples et
n’est pas activée par défaut. Les questions métier portant sur les données
restent du ressort du chatbot métier existant. La qualité OCR/tableaux dépend
toujours des moteurs installés ; toute anomalie sensible conserve une
abstention et une validation humaine.
