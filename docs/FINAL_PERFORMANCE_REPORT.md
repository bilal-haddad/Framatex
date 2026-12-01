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

## Conclusion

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
