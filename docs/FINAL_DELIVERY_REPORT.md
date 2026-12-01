# Rapport de livraison finale

## Sources et intégration

- Bilal : `feat/email-messaging-automation` à `f6ca75a90127cf2beee7226282693b98691b9084`.
- Rudolf : `main` à `071bde2f181a1e250ab776dd6eb55f284e2a2e7c`.
- Branche de consolidation historique : `integration/final-unified-framatex`.
- Branche livrée par cette mission : `integration/final-framatex-release-candidate`.
- Branche QA : `fix/final-platform-quality-assurance` (base `71a0a6d`, optimisation dashboard `fbd322b`).
- Merge d’intégration : `8afccb29b4a7505f566121127c0d1675b20ee204`.
- Commit de validation candidate publié : `e691cafcc74453ed30fa38014e71817aeacc55b8` (le SHA de tête peut évoluer uniquement par ajout de commits documentaires).

## Livré

Le socle Bilal (Client, documents, habilitations, mémoire proactive, notifications, email transactionnel et design) est conservé. Les ajouts Rudolf (chatbot/Gemini borné, citations, passages OCR, worker durable, Paddle facultatif, alertes préventives, setup fermé, stockage Supabase optionnel et laboratoire classificateurs) sont interconnectés.

Conflits résolus : migrations 0022/0023, schéma PostgreSQL forcé, routes mémoire antérieures, navigation chatbot/messagerie, recherche documentaire et dépendances Python. Une fuite d’alerte mémoire sur commande restreinte a été corrigée.

Versions réellement utilisées : Python 3.12.14, FastAPI 0.141.1, SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg 3.3.9, google-genai 2.34.0, Tesseract via pytesseract 0.3.13, Chromium 154. PaddleOCR 3.4.1/PaddlePaddle 3.3.1 ont été validés dans un environnement OCR séparé ; PP-StructureV3 reste bloqué par l’incompatibilité CPU documentée.

## Verdict

- **Démonstration : prête**, avec 139/139 contrôles globaux et les recettes spécialisées vertes.
- **Pilote industriel limité : prêt sous conditions**, après validation Windows native, sauvegarde opérateur et observation des KPI.
- **Production : non prête**, principalement à cause du palier 100 (p95 64,6 s, 3,67 % d’erreurs), de l’absence de test réel SMTP/Gemini autorisé et de la gouvernance/exploitation à finaliser.

Les résultats détaillés, limites, captures et procédures se trouvent dans les autres documents `FINAL_*`.

Les preuves visuelles versionnées sont dans `docs/evidence/final-unified/`. Les secrets, bases jetables, rapports bruts volumineux et fichiers de recette ne sont pas inclus dans Git.

Cette release candidate ajoute un plan hybride déterministe (`analysis.pipeline`), une validation réelle PaddleOCR dans un environnement séparé, un benchmark reproductible et une protection contre les écrasements concurrents de fiches commande. PP-StructureV3 reste expérimental bloqué par le runtime CPU observé.

La validation QA rejouée sur cette branche est de 311 tests Python, 23/23 suites JavaScript et 139/139 contrôles Chromium/API en 285 secondes. Les recettes spécialisées passent accès 15/15, suppression 5/5, mémoire 13/13, messagerie 11/11, assistant 7/7 et visuels 4/4. Les migrations PostgreSQL fraîche/Bilal 0023/Rudolf 0023 passent 3/3 avec extensions de recherche vérifiées. La charge QA a été rejouée à 10/25/50/100 utilisateurs et en soutenu 25/60 s ; le détail et les limites confirmées figurent dans `FINAL_PERFORMANCE_REPORT.md`. Les captures et rapports de ce run sont dans `docs/evidence/final-qa/`.
