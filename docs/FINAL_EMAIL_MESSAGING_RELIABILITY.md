# Finalisation de la messagerie réelle

## Corrections

- La branche `fix/final-email-messaging-reliability` repart de
  `design/final-landing-interactive` (dernier commit récupéré : `ca65c79`),
  qui contient déjà l’intégration Gmail OAuth `a88428f`.
- Un email simple associé à un Client peut désormais être adressé à une
  adresse externe différente : l’association métier n’est pas une obligation
  de destinataire lorsqu’aucun document n’est joint.
- Pour un message avec documents publiés, chaque adresse To, CC et CCI est
  contrôlée. Le Client autorisé, un administrateur ou un collaborateur ayant
  accès à la commande peuvent recevoir les documents ; une autre adresse est
  refusée avant la mise en file et à nouveau par le worker.
- La composition conserve le lien Client uniquement si son adresse est encore
  présente. Les contacts enregistrés sont proposés par autocomplétion et les
  adresses libres restent acceptées.
- Les messages Gmail affichent « Accepté par Gmail API » (les anciens statuts
  `accepted_smtp` restent compatibles en base), avec le fournisseur et
  l’identifiant retourné par Gmail pour la traçabilité.

## Fiabilité et sécurité

La réponse 2xx de Gmail signifie seulement que Gmail a accepté le message.
La livraison et la lecture ne sont pas affirmées. Les résultats incertains
restent soumis à une décision humaine avant toute nouvelle tentative. Les
pièces jointes utilisent les mêmes contrôles de publication et d’habilitation
que précédemment.

## Vérifications

- `node --check static/email-messaging.js` : réussi.
- Tests ciblés messagerie/Gmail : 11 réussis (dont le scénario d’adresse
  externe remplaçant le Client).
- La suite Python complète de la base précédente : 320 réussis.
- Les tests CI du commit final seront la référence de publication ; aucun email
  réel non autorisé n’a été envoyé pendant les recettes.

## Limites

La réception effective, les accusés de livraison et la lecture nécessitent une
preuve côté boîte destinataire et ne sont pas déduits de l’API Gmail.
