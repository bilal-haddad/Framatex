# Gmail API OAuth 2.0

Le fournisseur SMTP reste disponible. Pour contourner proprement le blocage du
mot de passe d'application, choisir `FRAMATEX_EMAIL_PROVIDER=gmail_api`.

1. Dans Google Cloud, créer un client OAuth **Desktop app** et autoriser
   uniquement `https://www.googleapis.com/auth/gmail.send`.
2. Configurer localement `FRAMATEX_GMAIL_CLIENT_ID` et
   `FRAMATEX_GMAIL_CLIENT_SECRET` sans les committer.
3. Exécuter `python scripts/gmail_oauth_authorize.py` sur le poste Windows du
   propriétaire du compte. Google effectue ses contrôles normalement.
4. Placer le refresh token imprimé uniquement dans
   `FRAMATEX_GMAIL_REFRESH_TOKEN`, puis définir `FRAMATEX_EMAIL_PROVIDER=gmail_api`.
5. Redémarrer FRAMATEX et utiliser « tester la connexion ». Cette vérification
   renouvelle le jeton mais n'envoie aucun message.

Le worker PostgreSQL, les quotas, les pièces jointes, l'idempotence et
l'historique restent communs. Une réponse 2xx de Gmail signifie seulement
« accepté par Gmail API », jamais livré ou lu. Une expiration/erreur OAuth
suspend la file et crée l'alerte existante ; aucun double envoi automatique
n'est déclenché après une coupure réseau incertaine.

Les recettes CI utilisent un fournisseur HTTP simulé. Aucun véritable email
n'est envoyé sans configuration et destinataire explicitement autorisés.
