# Messagerie réelle, automatisation et fiabilité

## Périmètre livré

Branche : `feat/email-messaging-automation`
Base auditée : `feat/proactive-business-memory` — `0e37e795ec0a74c5292fbe67a39a38aa9adaf6b0`
SHA de l'implémentation testée : `616a028016261d05b8e71cd15c8674ac7ec6e3f7`
Date : 30 novembre 2026

La plateforme dispose désormais d'une messagerie sortante indépendante du fournisseur, d'une outbox transactionnelle PostgreSQL et d'un worker séparé. Le mode initial est `simulation`; les automatisations et tout envoi réel sont désactivés par défaut.

## Architecture

1. Une opération métier écrit ses données, sa notification interne et, si la règle est activée, une ligne d'outbox dans la même transaction PostgreSQL.
2. La route métier ne contacte jamais SMTP.
3. Un worker séparé réserve les lignes avec `FOR UPDATE SKIP LOCKED`, un lease et une identité de worker.
4. Il revalide l'auteur, le Client, la publication et l'intégrité des pièces jointes.
5. Il contacte SMTP avec STARTTLS et validation de certificat en mode `test_real` ou `real` seulement.
6. Le résultat et chaque tentative sont historisés sans jamais prétendre qu'un message est livré ou lu.

Tables ajoutées : `outgoing_emails`, `outgoing_email_attachments`, `email_templates`, `email_automation_rules`, `email_delivery_attempts` et `email_system_state` (migration 0023).

## Interface

La rubrique administrateur **Messagerie** comprend : nouveau message, brouillons, file, messages acceptés/simulés, échecs, historique, modèles, automatisations et paramètres. La rédaction accepte À, CC, CCI, Client/collaborateur, commande, signature et pièces jointes autorisées. Les listes sont recherchables et automatiquement actualisées. Un bouton **Contacter le client** est présent dans les communications du Dossier Jaune.

Les statuts séparent brouillon, attente, traitement, nouvelle tentative, simulation, acceptation SMTP, échec permanent, résultat incertain, suspension et annulation. L'interface rappelle que l'acceptation SMTP ne prouve pas la livraison.

## Événements automatiques préparés

| Événement | Destinataire | Modèle | Déclenchement | Idempotence |
|---|---|---|---|---|
| Inscription reçue | Client | `registration_received` | Création du compte | ID Client |
| Compte activé | Client | `account_activated` | Activation effective | ID Client |
| Demande reçue | Client | `order_received` | Soumission | ID demande |
| Demande acceptée | Client | `order_accepted` | Dossier Jaune créé | ID demande |
| Demande refusée | Client | `order_rejected` | Refus enregistré | ID demande |
| Document demandé | Client | `document_requested` | Demande créée | ID demande documentaire + état |
| Correction demandée | Client | `document_correction` | Décision enregistrée | ID demande documentaire + état |
| Document partagé | Client | `document_shared` | Publication effective | ID partage |
| Affectation | Collaborateur | `assignment` | Droits effectivement enregistrés | Commande + utilisateur + dossiers |
| Validation / impact / contrôle qualité | Collaborateur habilité | `internal_action` | Notification métier adressée à un utilisateur encore habilité | Événement + utilisateur |
| Inscription / demande / affectation / document à vérifier | Administrateur | `admin_alert` | Événement interne correspondant | Événement + administrateur |
| Incident email | Administrateurs | `admin_alert` | Échec nécessitant une action | Code/ID incident |

Toutes les règles sont créées désactivées. Leur activation nécessite simultanément l'interrupteur individuel et `FRAMATEX_EMAIL_AUTOMATION_ENABLED=1`. Les notifications internes continuent à fonctionner lorsque SMTP est absent.

## Fiabilité et sécurité

- Secret SMTP lu uniquement depuis l'environnement local; absent de l'API, du navigateur, de PostgreSQL et des logs.
- STARTTLS avec `ssl.create_default_context()`; aucune option de désactivation des certificats.
- Validation stricte et déduplication des adresses; refus des retours ligne dans les en-têtes.
- Liste fermée de destinataires en `test_real`.
- Quotas atomiques par verrou PostgreSQL : 50 destinataires/24 h et 3 messages/minute par défaut.
- Clé d'idempotence unique pour les actions manuelles et les événements métier.
- Backoff exponentiel avec jitter, nombre maximal de tentatives et séparation des erreurs temporaires, permanentes et incertaines.
- Une coupure après début de transmission ou un lease expiré conduit à `uncertain`, jamais à une réexpédition aveugle.
- Authentification ou TLS refusés suspendent globalement la file et créent une action administrateur.
- Pièces jointes limitées, empreinte SHA-256 vérifiée et publication réévaluée juste avant envoi.
- Aucun relais ouvert : seul un administrateur actif peut composer et une révocation de ses droits bloque les pièces jointes en attente.

## Démarrage Windows

`scripts/windows_runtime.py` lance et supervise le worker séparément d'Uvicorn. Il utilise des journaux distincts, l'attache au Job Windows, l'arrête avec FRAMATEX et limite les redémarrages automatiques. `scripts/start_windows.cmd` reste l'unique commande utilisateur.

## Tests exécutés

| Suite | Résultat |
|---|---|
| Suite Python globale PostgreSQL | 262/262 réussis |
| Tests Python messagerie et régression NUL | 9/9 réussis |
| Test statique JavaScript spécifique | Réussi |
| Suites JavaScript existantes | Toutes réussies |
| Chromium messagerie réel, 1440 px et 390 px | 11/11 réussis |
| Recette globale API + Chromium | 135/135 réussis |
| Charge PostgreSQL, 10/25/50/100 producteurs | Réussi |
| Files 100/500/1 000, workers 1/2/4 | Tous les messages traités une fois |
| SMTP lent, 451, interruption, quota | Comportements attendus, SMTP simulé |
| Migration 0023 rejouée sur PostgreSQL rempli | Réussie, aucune perte de lignes |
| Redémarrage réel PostgreSQL 17 sur base jetable | Message conservé puis repris |

Les résultats complets de charge figurent dans `docs/EMAIL_LOAD_TEST_REPORT.md`. La recette globale a notamment validé par clic réel « même email déposé deux fois → Doublon détecté », les parcours Client/FRAMATEX, les résolutions 1440/1024/820/390 px, la résilience et la migration PostgreSQL remplie. Les recettes génèrent leurs captures dans le dossier indiqué par l'option `--output`.

## Régressions reproduites et corrigées

- Une extraction de corps d'email pouvait contenir `0x00`. PostgreSQL refusait alors l'index plein texte avant la réponse de détection de doublon. L'indexation remplace uniquement ce caractère interdit ; le fichier original et son SHA-256 restent inchangés, donc les contrôles de doublon ne sont pas affaiblis.
- Les tests d'impact et de fiche commande dépendaient d'un état global ou d'un ordre SQL implicite. Les recettes réutilisent désormais le rôle existant et vérifient le contenu métier sans supposer l'ordre des lignes.

## Limites honnêtes

- Aucun email Gmail réel n'a été envoyé : aucun secret ni destinataire autorisé n'a été fourni dans l'environnement de recette.
- Une acceptation SMTP ne prouve ni la livraison, ni l'affichage en boîte de réception, ni la lecture.
- La réputation du domaine, SPF, DKIM, DMARC, les limites Google et les retours de non-livraison restent externes à FRAMATEX.
- La consultation d'une boîte entrante n'est pas incluse.
- Les emails automatiques sont préparés mais volontairement inactifs après installation.
- Les événements sans modèle métier exploitable aujourd'hui — tâche générique, échéance documentaire et retard calculé — ne sont pas simulés. L'outbox et les règles sont prêtes à recevoir ces événements lorsqu'une source métier réelle les produira.
- Le p95 HTTP reste inférieur à 400 ms avec 25 et 50 requêtes simultanées sur la machine de recette. Le palier 100 n'est pas validé : 18/100 requêtes ont expiré/échoué autour de 30 s sur l'unique processus local. Voir le rapport de charge.
- Le chatbot n'a pas été modifié.

Configuration détaillée : `docs/EMAIL_CONFIGURATION_WINDOWS.md`. Diagnostic : `docs/EMAIL_TROUBLESHOOTING.md`.

Le SHA exact de la branche poussée est communiqué dans la livraison Git et dans le rapport final de remise (un commit ne peut pas contenir sa propre empreinte sans la modifier).
