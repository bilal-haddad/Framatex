# Rapport de charge — outbox email

Date : 30 novembre 2026
Moteur : PostgreSQL 17, base fictive isolée `framatex_test`
Réseau SMTP : **entièrement simulé** ; aucun email réel envoyé

## Producteurs concurrents

| Producteurs | Durée totale | Latence médiane d'insertion |
|---:|---:|---:|
| 10 | 0,0843 s | 51,01 ms |
| 25 | 0,0551 s | 18,62 ms |
| 50 | 0,1102 s | 27,04 ms |
| 100 | 0,1860 s | 31,19 ms |

Les 100 événements rejoués deux fois ont produit exactement 100 lignes : la clé d'idempotence a empêché les doublons.

## Routes HTTP réelles

Uvicorn, l'authentification, FastAPI, SQLAlchemy et PostgreSQL ont été sollicités par de vraies requêtes concurrentes. Le worker est resté actif en mode simulation.

| Requêtes simultanées | Débit | Moyenne | Médiane | p95 | p99 | Erreurs |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 40,54 req/s | 215,17 ms | 219,38 ms | 233,41 ms | 233,41 ms | 0 |
| 25 | 60,87 req/s | 346,15 ms | 360,88 ms | 389,32 ms | 394,03 ms | 0 |
| 50 | 75,78 req/s | 316,19 ms | 320,93 ms | 361,46 ms | 384,86 ms | 0 |
| 100 | 3,24 req/s | 21 495,80 ms | 30 488,60 ms | 30 668,43 ms | 30 681,28 ms | 18 |

La cible p95 inférieure à deux secondes est largement tenue aux paliers raisonnables demandés de 25 et 50 utilisateurs. Le palier brutal de 100 requêtes simultanées dépasse en revanche la capacité de l'unique processus local : 18 opérations ont reçu une erreur/expiration au lieu d'être confirmées. Elles ne sont pas comptées comme événements acceptés et ne constituent donc pas une perte silencieuse, mais ce palier n'est **pas validé** pour l'exploitation.

La suppression de l'appel redondant à l'initialisation des modèles/règles dans chaque rédaction a éliminé plusieurs dizaines de requêtes SQL par message. Le pool a culminé à 13 connexions observées. Sur la machine de recette (3 CPU), le RSS Uvicorn est passé de 125,26 Mio avant charge à 142,25 Mio après les quatre paliers. Les échantillons CPU étaient de 76,8 %, 87,6 %, 66,6 % et 2,7 % respectivement ; la dernière valeur basse correspond principalement à de l'attente/timeout, pas à un meilleur débit.

## Files et workers

| Messages | Workers | Insertion | Vidage | Débit |
|---:|---:|---:|---:|---:|
| 100 | 1 | 0,0904 s | 1,2983 s | 77,0 msg/s |
| 100 | 2 | 0,1176 s | 0,4333 s | 230,8 msg/s |
| 100 | 4 | 0,0878 s | 0,4706 s | 212,5 msg/s |
| 500 | 1 | 0,4795 s | 2,6042 s | 192,0 msg/s |
| 500 | 2 | 0,5052 s | 2,1795 s | 229,4 msg/s |
| 500 | 4 | 0,4776 s | 2,0410 s | 245,0 msg/s |
| 1 000 | 1 | 0,9125 s | 4,6715 s | 214,1 msg/s |
| 1 000 | 2 | 0,9119 s | 4,1429 s | 241,4 msg/s |
| 1 000 | 4 | 0,8528 s | 4,1240 s | 242,5 msg/s |

Chaque message a exactement une tentative. `FOR UPDATE SKIP LOCKED`, le lease et le verrou transactionnel de capacité empêchent deux workers de traiter la même ligne.

## Défaillances simulées

| Scénario | Résultat |
|---|---|
| SMTP lent (50 ms) | `accepted_smtp`, 0,0741 s, faux serveur en mémoire |
| Réponse SMTP 451 | `retry`, backoff programmé |
| Worker interrompu avec lease expiré | `uncertain`, aucune réexpédition aveugle |
| Quota de 50 destinataires atteint | 0 nouveau message réservé |
| Deux workers concurrents | Une tentative par message, aucun doublon |
| PostgreSQL 17 redémarré avec un message en attente | même ID retrouvé `pending`, puis repris en `simulation` |

## Interprétation

Ces chiffres mesurent le moteur local et le worker simulé, pas Gmail ni Internet. Ils prouvent la stabilité transactionnelle jusqu'à 1 000 éléments en file et quatre workers, ainsi que la cible HTTP jusqu'à 50 utilisateurs simultanés. Ils ne prouvent pas une capacité de 100 requêtes simultanées sur ce poste. Les valeurs sont reproductibles avec `scripts/load_test_email_outbox.py` et `scripts/load_test_email_http.py` sur une base jetable.

Aucune mesure strictement comparable « avant » n'existe pour la route email, puisqu'elle n'existait pas sur le SHA de départ. Le rapport n'invente donc pas de baseline. Les routes métier préexistantes sont couvertes par la suite globale et les recettes Chromium sans modification de leur logique.
