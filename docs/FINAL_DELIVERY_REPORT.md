# Rapport de livraison finale

## Sources et intégration

- Bilal : `feat/email-messaging-automation` à `f6ca75a90127cf2beee7226282693b98691b9084`.
- Rudolf : `main` à `071bde2f181a1e250ab776dd6eb55f284e2a2e7c`.
- Branche : `integration/final-unified-framatex`.
- Merge d’intégration : `8afccb29b4a7505f566121127c0d1675b20ee204`.
- Le SHA exact publié est celui renvoyé par `git rev-parse integration/final-unified-framatex`; il est aussi indiqué dans le compte rendu de la pull request.

## Livré

Le socle Bilal (Client, documents, habilitations, mémoire proactive, notifications, email transactionnel et design) est conservé. Les ajouts Rudolf (chatbot/Gemini borné, citations, passages OCR, worker durable, Paddle facultatif, alertes préventives, setup fermé, stockage Supabase optionnel et laboratoire classificateurs) sont interconnectés.

Conflits résolus : migrations 0022/0023, schéma PostgreSQL forcé, routes mémoire antérieures, navigation chatbot/messagerie, recherche documentaire et dépendances Python. Une fuite d’alerte mémoire sur commande restreinte a été corrigée.

Versions réellement utilisées : Python 3.12.14, FastAPI 0.141.1, SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg 3.3.9, google-genai 2.34.0, Tesseract via pytesseract 0.3.13, Chromium 154. Paddle n’était pas installé.

## Verdict

- **Démonstration : prête**, avec 139/139 contrôles globaux et les recettes spécialisées vertes.
- **Pilote industriel limité : prêt sous conditions**, après validation Windows native, sauvegarde opérateur et observation des KPI.
- **Production : non prête**, principalement à cause du palier 100 (p95 64,6 s, 3,67 % d’erreurs), de l’absence de test réel SMTP/Gemini autorisé et de la gouvernance/exploitation à finaliser.

Les résultats détaillés, limites, captures et procédures se trouvent dans les autres documents `FINAL_*`.

Les preuves visuelles versionnées sont dans `docs/evidence/final-unified/`. Les secrets, bases jetables, rapports bruts volumineux et fichiers de recette ne sont pas inclus dans Git.
