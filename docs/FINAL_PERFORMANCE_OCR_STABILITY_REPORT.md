# Final performance et stabilité OCR

Branche : `fix/final-performance-ocr-stability`
Base : `6bdf0d837e2892a4e0a4b776182f473aedebd867`

## Causes racines

- QA-002 : le dashboard construisait plusieurs rapports coûteux par commande,
  avec des lectures relationnelles répétées sous concurrence. L'absence de
  période SQL bornée amplifiait le coût lorsque l'historique grandissait.
- OCR : PP-StructureV3 (PaddlePaddle 3.3.1 / PaddleX 3.4.3) atteint une
  instruction oneDNN PIR non implémentée (`ArrayAttribute<DoubleAttribute>`).
  Ce n'est pas une erreur applicative masquée.

## Corrections livrées

- Sélecteur mois/année, mois courant par défaut et rubrique des anciennes
  commandes actives dans le dashboard.
- Filtrage PostgreSQL des commandes visibles et des affectations, index
  additifs de migration `0025`, pagination conservée.
- Préchargement groupé des opérations, documents, alertes, exigences,
  ambiguïtés, engagements, inspections Excel et audit. Les règles d'accès
  serveur ne sont pas modifiées.
- Tesseract reste le repli documenté ; PaddleOCR classique est mesuré mais
  PP-StructureV3 n'est pas activé tant qu'une combinaison compatible n'est pas
  validée. L'environnement OCR est indépendant (`/tmp/framatex-ocr-venv`).

## Preuves

- 312 tests Python : réussis (2 avertissements de dépendances uniquement).
- 23 suites JavaScript : réussies.
- Recette globale réelle Chromium/API : 139/139, aux résolutions 1920, 1440,
  1024, 820 et 390 px.
- Mémoire métier 13/13, messagerie 11/11, assistant 7/7, accès 15/15,
  suppression/restauration 5/5 (un premier run flaky a été rejoué avec succès),
  3D 4/4.
- Migrations : fresh, Bilal-0023 et Rudolf-0023 atteignent `0025` avec
  sentinelles préservées ; smoke PostgreSQL et recherche/login réussis.
- Profilage dashboard : 519 → 79 requêtes SQL et 388 → 152 ms sur 30
  commandes dans l'échantillon instrumenté.

## Charge réellement démontrée

| Charge | Requêtes | p95 | Erreurs | Verdict |
|---:|---:|---:|---:|---|
| 10 | 180 | 1 657 ms | 0 | PASS recette |
| 25 | 450 | 3 964 ms | 0 | PASS recette |
| 50 | 900 | 9 940 ms | 0 | PASS recette, latence élevée |
| 100 | 310 avant garde-fou | 3 561 ms | 162 (52,26 %) | NO-GO |
| 25 pendant 300 s | 5 730 | 5 743 ms | 0 | PASS soutenu |

Le test à 100 est arrêté par le garde-fou après refus/réinitialisations de
connexions ; il ne constitue pas une capacité validée. Aucune perte ni doublon
n'a été observé aux paliers réussis. Les JSON et logs sont dans
`docs/evidence/final-qa/`.

## Décision OCR

PP-StructureV3 reste **NO-GO expérimental** sur CPU dans cet environnement.
Forcer `enable_mkldnn=False` évite l'exception mais le processus est tué par la
consommation mémoire ; cette option n'est donc pas un correctif fiable. Le
benchmark hybride reste exact à 16/16 tokens avec Tesseract (0,612 s) et
PaddleOCR classique (2,961 s d'inférence, 801 Mio RSS).

## Verdict

La branche est prête pour une démonstration et un pilote de petite équipe,
avec dashboard borné et tests complets verts. Elle n'est pas déclarée prête
pour 100 utilisateurs simultanés ni pour l'extraction structurée PP-StructureV3
en production. Aucun test n'a été affaibli et `main` n'a pas été modifiée.
