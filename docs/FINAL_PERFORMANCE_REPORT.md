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

## Outbox email, simulation uniquement

- 100 producteurs concurrents : 0,196 s, insertion médiane 34,34 ms.
- 1 000 messages : 187,2 msg/s avec 1 worker; 234,0 avec 2; 236,5 avec 4.
- 100 événements idempotents doublés : exactement 100 lignes.
- Échec SMTP temporaire simulé : statut `retry`; lease expiré : `uncertain`; quota atteint : 0 message réclamé.

## Conclusion

La plateforme est adaptée à une démonstration et à un pilote de petite équipe. Elle n’est pas validée pour 100 utilisateurs simultanés sur cette topologie. Avant production : profiler/agréger le dashboard, supprimer les requêtes N+1, dimensionner le pool par nombre de processus, séparer les aperçus/OCR et refaire un test soutenu sur l’infrastructure cible.
