# Matrice finale de couverture fonctionnelle

Légende : ✅ validé par clics/API ou test automatisé ; ◐ simulation ou dépendance externe ; ⚠ limitation ; — non exécuté.

| Domaine | Profils | Couverture | Résultat |
|---|---|---|---|
| Landing, navigation, sessions, authentification | public, admin, collaborateur, client | routes, déconnexion, révocation, responsive | ✅ |
| Espace Client et isolation A/B | client A/B, admin | inscription, activation, demandes, documents, partages, retrait | ✅ |
| Dashboard, commandes, Dossier Jaune | interne | création, 4 sous-dossiers, recherche, KPI, historique | ✅ |
| Checklist 22 exigences, complétude et cohérence | admin, responsable | états, justificatifs, décisions humaines, Excel | ✅ |
| Documents et versions | admin, collaborateur, client | PDF/DOCX/XLSX/image/EML/CSV, SHA-256, doublon, corbeille | ✅ |
| OCR et recherche | interne | natif, scan, Tesseract, PaddleOCR, index PostgreSQL, citations | ✅ / ⚠ PP-StructureV3 CPU |
| Habilitations | chef, techniciens A/B/C | affectations, sous-dossiers, révocation, URLs directes | ✅ |
| Mémoire métier | admin, collaborateur | alias, variantes, partenaires multiples, commentaires, persistance | ✅ |
| Notifications et audit | interne, client | événements, historique, actions, isolation | ✅ |
| Messagerie et automatisations | admin | brouillon, aperçu, simulation, outbox, idempotence, suspension | ✅ simulation / ◐ SMTP réel |
| Chatbot, Gemini, assistant | interne | questions métier, citations, navigation, repli déterministe | ✅ local / ◐ Gemini réel |
| Workers, migrations, démarrage | opérateur | PostgreSQL, reprise et smoke ; Windows natif | ✅ PostgreSQL / — Windows natif |

Inventaire technique associé : 249 routes API, 48 assets HTML/JS, 104 modules Python, 7 migrations, 44 modules de tests Python et 23 suites CJS.
