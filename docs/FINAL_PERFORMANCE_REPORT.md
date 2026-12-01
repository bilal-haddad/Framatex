# Rapport final de performance

Machine de recette : Linux, 3 CPU visibles, 9,7 Gio de RAM, PostgreSQL 17 isolé. Scénario lourd par utilisateur : connexion, création de commande, six requêtes d’ouverture, trois dépôts, aperçus, recherche, validation, suppression/restauration, habilitation, audit et dashboard.

## Web, quatre workers Uvicorn

| Utilisateurs simultanés | Requêtes | Débit | p50 | p95 | p99 | Erreurs | RSS max |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 180 | 16,0/s | 254 ms | 1 998 ms | 3 557 ms | 0 | 845 Mo |
| 25 | 450 | 19,0/s | 450 ms | 5 517 ms | 6 647 ms | 0 | 1 144 Mo |
| 50 | 900 | 12,5/s | 1 091 ms | 26 669 ms | 34 634 ms | 0 | 1 316 Mo |
| 100 | 1 800 | 7,0/s | 4 019 ms | 64 647 ms | 120 103 ms | 66 (3,67 %) | 1 787 Mo |

Intégrité après le palier 100 : 185 créations reconnues, 185 commandes en base, 185 événements d’audit, 0 nom dupliqué, 555 documents.

Le palier 100 **échoue au critère de service**. Les dashboards concurrents ont atteint plus de 130 s; des erreurs 500 et réinitialisations ont aussi touché historique/habilitations. Quatre workers améliorent légèrement le débit à 25, mais dégradent le p95 à 50 sur cette machine. Aucun réglage multi-worker n’est donc imposé par défaut sous Windows.

## Rejeu release candidate — 1 décembre 2026

Le même scénario a été rejoué sur la branche `integration/final-framatex-release-candidate`, avec PostgreSQL 17 isolé, quatre workers, `--open full`, 4 utilisateurs par seconde pendant 1 seconde à chaque palier. Les rapports bruts sont versionnés dans `docs/evidence/final-release-candidate/`.

| Utilisateurs simultanés | Requêtes | Débit | p50 | p95 | p99 | Erreurs | RSS max | Verdict |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 10 | 180 | 23,3/s | 164 ms | 1 652 ms | 1 791 ms | 0 (0 %) | 820 Mo | PASS |
| 25 | 450 | 17,3/s | 464 ms | 5 929 ms | 8 053 ms | 0 (0 %) | 1 265 Mo | PASS |
| 50 | 900 | 10,6/s | 1 207 ms | 36 908 ms | 39 521 ms | 0 (0 %) | 1 592 Mo | seuil atteint |
| 100 | 1 800 | 10,3/s | 2 714 ms | 37 881 ms | 69 511 ms | 9 (0,5 %) | 1 146 Mo | NO-GO |

Le déroulé multi-palier s’arrête volontairement à 50 dès que le p95 dépasse 30 secondes, conformément au garde-fou du test. Le palier 100 a donc été exécuté séparément : 100 créations, 100 accusés de réception, 100 événements d’audit, 0 doublon de nom et 300 documents. Les neuf erreurs observées comprennent des réponses 500 sur habilitations/suppression/tableau de bord et des réinitialisations de connexion sur restauration/tableau de bord. La limite de production à 100 utilisateurs est confirmée, sans affaiblissement du test.

## Outbox email, simulation uniquement

- 100 producteurs concurrents : 0,196 s, insertion médiane 34,34 ms.
- 1 000 messages : 187,2 msg/s avec 1 worker; 234,0 avec 2; 236,5 avec 4.
- 100 événements idempotents doublés : exactement 100 lignes.
- Échec SMTP temporaire simulé : statut `retry`; lease expiré : `uncertain`; quota atteint : 0 message réclamé.

## Correctif `fix/final-performance-ocr-stability` — 1 décembre 2026

Le correctif est basé sur `6bdf0d837e2892a4e0a4b776182f473aedebd867` et ajoute le
filtrage mensuel PostgreSQL (migration `0025`), les index de période/habilitation
et le préchargement groupé des relations utilisées par le dashboard. Sur un
profilage reproductible de 30 commandes, le rendu est passé de 519 à 79
instructions SQL et de 388 à 152 ms. Ce profilage ne remplace pas un benchmark
de production, mais confirme la suppression des principaux N+1 observés.

| Palier final | Requêtes | p50 | p95 | p99 | Erreurs | RSS max | Intégrité |
|---:|---:|---:|---:|---:|---:|---:|---|
| 10 | 180 | 184 ms | 1 657 ms | 1 773 ms | 0 | 797 Mo | 85 créations, 0 doublon |
| 25 | 450 | 414 ms | 3 964 ms | 4 936 ms | 0 | 1 218 Mo | idem |
| 50 | 900 | 1 291 ms | 9 940 ms | 10 760 ms | 0 | 1 426 Mo | idem |
| 100 | 310 avant arrêt | 1 715 ms | 3 561 ms | 3 823 ms | 162 (52,26 %) | 818 Mo | 10 créations, 0 doublon |

Le palier 100 a déclenché le garde-fou du générateur de charge (connexions
réinitialisées/refusées et arrêt du serveur de recette) ; il n'a donc pas produit
1 800 requêtes ni une preuve de capacité. Il reste **NO-GO** à 100 utilisateurs
sur cette machine (3 CPU, 9,7 Gio RAM). Les paliers 10–50 n'ont perdu aucune
donnée et n'ont produit aucun doublon. Les JSON bruts sont dans
`docs/evidence/final-qa/load-final-10-25-50.json` et `load-final-100.json`.

Le test soutenu de 300 secondes à 25 utilisateurs a terminé avec 5 730 requêtes,
18,3 req/s, p50 502 ms, p95 5 743 ms, p99 7 750 ms, zéro erreur, 1 371 Mo RSS,
380 créations, 380 audits, 1 140 documents et zéro doublon. Le JSON est
`docs/evidence/final-qa/load-final-sustained-25-300.json`. Cette stabilité ne
permet pas d'extrapoler à 100 utilisateurs.

## OCR et PP-StructureV3

Dans l'environnement indépendant `/tmp/framatex-ocr-venv` (Python 3.12.14,
PaddlePaddle 3.3.1, PaddleOCR 3.4.1, PaddleX 3.4.3), PP-StructureV3 s'initialise
mais son inférence CPU échoue avec `ConvertPirAttribute2RuntimeAttribute` dans
oneDNN/PIR (`ArrayAttribute<DoubleAttribute>`). La reproduction est versionnée
dans `docs/evidence/final-qa/pp-structure-qa.json`. La désactivation oneDNN
supprime l'exception mais dépasse les ressources disponibles (processus tué) ;
PP-StructureV3 reste donc expérimental et n'est pas activé.

Le benchmark réel sur `hybrid-fixture.png` donne 16/16 tokens exacts avec
Tesseract (0,612 s) et PaddleOCR classique (2,961 s après 6,261 s d'initialisation,
801 Mio RSS). Le pipeline applicatif conserve Tesseract comme repli ; aucune
précision de tableaux PP-Structure n'est déclarée tant que ce blocage n'est pas
levé par une combinaison officiellement compatible.

## Rejeu QA — branche `fix/final-platform-quality-assurance`

Le scénario identique (`--open full`, quatre workers, PostgreSQL 17 isolé) a été exécuté avant et après la correction de QA. La correction réutilise le rapport de cohérence par commande pendant le même rendu du dashboard et de ses priorités ; elle ne change ni le périmètre visible ni les droits.

| Palier | Avant p95 | Après p95 | Avant erreurs | Après erreurs | Observation |
|---:|---:|---:|---:|---:|---|
| 10 | 1 655 ms | 1 648 ms | 0 % | 0 % | PASS |
| 25 | 5 442 ms | 5 206 ms | 0 % | 0 % | PASS |
| 50 | 39 606 ms | **24 651 ms** | 0 % | 0 % | amélioration, sous le seuil d’arrêt de 30 s |
| 100 | 48 252 ms | 80 939 ms | 0,61 % | **5,78 %** | NO-GO, variabilité/saturation confirmée |

Le run après correction à 100 a produit 104 erreurs sur 1 800 requêtes (principalement habilitations, suppression/restauration et dashboards), sans perte : 185 commandes créées, 185 événements d’audit et 555 documents. La charge soutenue de 25 utilisateurs pendant 60 secondes a produit 1 378 requêtes, 0 erreur, p95 5 295 ms et p99 7 977 ms.

Les journaux montrent que le dashboard est le goulet principal : sous 100 utilisateurs, ses requêtes concurrentes restent entre 80 et 160 secondes. La correction de cache réduit le travail redondant mais ne suffit pas à rendre 100 utilisateurs acceptable. Avant production, il faut agréger le dashboard en SQL, supprimer les parcours N+1 restants, dimensionner le pool par processus, séparer aperçus/OCR et refaire un test soutenu sur l’infrastructure cible.

La plateforme est adaptée à une démonstration et à un pilote de petite équipe. Elle n’est pas validée pour 100 utilisateurs simultanés sur cette topologie.
