# Matrice de couverture fonctionnelle QA

Inventaire initial automatisé complété par la lecture des routes, modules et recettes existantes.

| Domaine | Emplacements principaux | Profils | Tests existants | État initial de cette mission |
|---|---|---|---|---|
| Public, landing, authentification et sessions | `app/main.py`, `app/auth_routes.py`, `static/landing*` | public, tous comptes | `test_landing.py`, `test_sessions_ui.py`, recette Chromium | À rejouer |
| Espace Client et demandes | `app/client_routes.py`, `app/client_workflow.py`, `static/client` | client, admin | `test_client_backend.py`, `test_client_workflow.py`, `test_client_workflow_frontend.cjs` | À rejouer |
| Commandes et Dossier Jaune | `app/internal_routes.py`, `app/order_sheet.py`, `static/dossier.js` | interne habilité | `test_workspace.py`, `test_internal_operations.py`, recette globale | À rejouer |
| Quatre sous-dossiers, checklist et complétude | `app/completeness*`, `app/spec*`, `static/dossier.js` | admin, responsable, technicien | `test_completeness.py`, `test_spec.py`, `test_standard_checklist.py` | À rejouer |
| Documents, versions, corbeille, aperçus | `app/document*`, `app/document_deletion_routes.py` | selon habilitation | `test_document_workspace.py`, `test_document_deletion_ui.py` | À rejouer |
| OCR, extraction et recherche | `app/intake.py`, `app/paddle_ocr.py`, `app/document_search.py`, workers | interne | `test_intake.py`, `test_search_engine.py`, benchmark hybride | Partiel, PP-StructureV3 documenté bloqué |
| Mémoire métier et partenaires | `app/business_memory_routes.py`, `static/business-memory.js` | interne | `test_business_memory.py`, recette mémoire | À rejouer |
| Notifications et habilitations | `app/access*`, `app/notification*` | admin, interne, client | `test_access_management.py`, `test_access_notifications.py` | À rejouer |
| Messagerie, outbox et automatisations | `app/email*`, `app/mail*`, `scripts/load_test_email*` | admin | `test_mail.py`, `test_email_frontend.cjs` | Simulation ; SMTP réel conditionnel |
| Chatbot, Gemini et assistant de navigation | `app/assistant*`, `app/business_chat_queries.py` | interne autorisé | `test_assistant_chat.py`, `test_document_citation_frontend.cjs` | Gemini réel conditionnel |
| ORLI, matières, qualité, impact et partage | `app/orli*`, `app/material*`, `app/quality*`, `app/impact*`, `app/sharing*` | interne habilité | suites Python et CJS dédiées | À rejouer |
| Migrations, extensions, démarrage Windows | `migrations/`, `scripts/windows_runtime.py`, `scripts/start_windows.cmd` | opérateur | scripts smoke/migration/Windows | PostgreSQL déjà validé ; Windows natif non disponible ici |

Cette matrice sépare le code présent, le test automatisé existant et la validation réellement rejouée pendant cette mission.
