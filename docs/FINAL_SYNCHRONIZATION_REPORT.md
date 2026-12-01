# Synchronisation et collaboration

## Flux validés

- PostgreSQL reste la source de vérité des commandes, documents, notifications, jobs OCR et outbox email.
- Les notifications sont idempotentes par événement et destinataire ; le polling groupé de la cloche est suspendu dans les onglets cachés, accéléré par `BroadcastChannel` et limité à une requête toutes les 15 secondes.
- Les dépôts documentaires créent/rejouent la file OCR durable ; les jobs possèdent un lease, un nombre de tentatives et une reprise après interruption.
- Une modification de fiche commande renvoie une `revision`. `If-Unmodified-Since` et un verrou PostgreSQL de ligne empêchent désormais l’écrasement silencieux d’une modification concurrente ; le serveur renvoie 409 avec la révision courante.

## Tests

- API de fiche : lecture, écriture concurrente avec révision obsolète : **28 tests ciblés verts** avec OCR/intake.
- Le scénario global historique couvre les clics Chromium et les dépôts, mais la collaboration simultanée multi-navigateurs Windows n’a pas été rejouée nativement dans cet environnement Linux.
- Les notifications multi-onglets ont été vérifiées par la recette existante ; aucun doublon d’événement n’a été observé.

## Choix de transport

Le polling groupé reste préférable à SSE/WebSocket pour la topologie locale Windows : aucune nouvelle connexion persistante, aucun worker spécialisé et une fréquence suffisante pour le pilotage métier. Un test de latence ciblé SSE pourra être ajouté seulement si le pilote démontre un besoin inférieur à 15 secondes.

## Limites restantes

Le tableau de bord conserve des calculs coûteux par commande et la charge 100 utilisateurs reste insuffisante pour la production. La prochaine optimisation doit agréger les priorités et les historiques côté SQL, puis rejouer exactement le même scénario.
