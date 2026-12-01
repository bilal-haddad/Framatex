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

La plateforme est adaptée à une démonstration et à un pilote de petite équipe. Elle n’est pas validée pour 100 utilisateurs simultanés sur cette topologie. Avant production : profiler/agréger le dashboard, supprimer les requêtes N+1, dimensionner le pool par nombre de processus, séparer les aperçus/OCR et refaire un test soutenu sur l’infrastructure cible.
