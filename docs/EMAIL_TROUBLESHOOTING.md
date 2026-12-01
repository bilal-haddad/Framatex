# Dépannage de la messagerie FRAMATEX

## États à interpréter

| État | Signification | Action |
|---|---|---|
| Brouillon | Non remis au worker | Modifier ou mettre en file |
| En attente / planifié | Persisté dans PostgreSQL | Attendre le worker et vérifier son heartbeat |
| Nouvelle tentative | Erreur temporaire avant résultat certain | Laisser le backoff exponentiel agir |
| Accepté par SMTP | Le serveur SMTP a accepté au moins un destinataire | Ne pas conclure à la livraison ou à la lecture |
| Simulé | Aucun appel réseau SMTP | État normal en recette |
| Échec permanent | Rejet définitif ou contenu invalide | Corriger puis relancer manuellement |
| Résultat incertain | Connexion interrompue après début de transmission ou lease expiré | Vérifier côté fournisseur avant toute réexpédition |
| Suspendu | Configuration, permission ou sécurité à corriger | Corriger la cause puis réactiver explicitement |

## « SMTP non configuré »

Vérifier dans le `.env` local : hôte, port, utilisateur, adresse expéditeur et mot de passe. Une valeur vide suffit à empêcher un envoi réel. Le secret n'apparaît volontairement jamais dans l'interface.

## Authentification Gmail refusée

Utiliser un mot de passe d'application, pas le mot de passe principal. Vérifier la validation en deux étapes, l'adresse exacte et l'absence d'espace ajouté. Une erreur d'authentification suspend la file pour éviter une boucle de tentatives.

## Erreur TLS

FRAMATEX utilise STARTTLS avec le magasin de certificats du système et ne désactive jamais la validation. Vérifier l'heure Windows, les certificats racine, le proxy/antivirus local et le port 587. Ne pas contourner la validation TLS.

## Message bloqué dans la file

Dans **Messagerie > Paramètres**, contrôler : worker activé, heartbeat récent, absence de suspension et quotas. Le quota par défaut est de 50 destinataires sur 24 heures et 3 messages par minute. Un destinataire en À, CC ou CCI compte dans le quota.

Consulter les journaux `email-worker-*.err.log`. Ils ne contiennent pas le mot de passe. Une file persistante survit au redémarrage de FRAMATEX.

## Pièce jointe refusée

Une pièce jointe doit être explicitement publiée pour le Client associé à la commande. La version doit rester courante, approuvée, non supprimée et non sensible. Ces conditions sont contrôlées à la rédaction puis une seconde fois par le worker. Une révocation après mise en file bloque donc l'envoi.

## Résultat incertain

Ne pas cliquer automatiquement sur « Relancer ». Rechercher d'abord le `Message-ID` dans le fournisseur ou la boîte envoyée. Cet état existe précisément pour prévenir un double envoi après une coupure réseau.

## Incident partiel

Si certains destinataires seulement sont refusés, le message reste `Accepté par SMTP`, les destinataires refusés sont tracés et une action administrateur est créée. Ne renvoyer qu'aux adresses réellement refusées.

## Vérifications locales sans envoi réel

```powershell
$env:FRAMATEX_EMAIL_MODE="simulation"
python -m pytest -q tests/test_email_messaging.py
node tests/test_email_frontend.cjs
```

Pour la charge, utiliser exclusivement une base PostgreSQL dont le nom contient `test` ou `recette` :

```powershell
python scripts/load_test_email_outbox.py --output data\email-load-results.json
```

Le script refuse une base dont le nom ne prouve pas son caractère jetable et remplace SMTP par un faux serveur en mémoire.
