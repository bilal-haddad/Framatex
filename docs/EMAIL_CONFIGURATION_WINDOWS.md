# Configuration de la messagerie sous Windows

## Principe de sécurité

FRAMATEX démarre en `simulation`. Dans ce mode, le worker traite la file sans ouvrir de connexion SMTP. Le mot de passe SMTP doit rester uniquement dans le fichier local `.env`, déjà exclu de Git. Il n'est ni enregistré dans PostgreSQL, ni renvoyé au navigateur, ni écrit dans les journaux.

Copier les variables de `.env.example` dans le `.env` local puis adapter uniquement les valeurs nécessaires :

```dotenv
FRAMATEX_EMAIL_MODE=simulation
FRAMATEX_EMAIL_PROVIDER=smtp
FRAMATEX_EMAIL_AUTOMATION_ENABLED=false
FRAMATEX_EMAIL_WORKER_ENABLED=true
FRAMATEX_EMAIL_FROM_NAME=FRAMATEX
FRAMATEX_EMAIL_FROM_ADDRESS=framatex.test@gmail.com
FRAMATEX_SMTP_HOST=smtp.gmail.com
FRAMATEX_SMTP_PORT=587
FRAMATEX_SMTP_STARTTLS=true
FRAMATEX_SMTP_USER=framatex.test@gmail.com
FRAMATEX_SMTP_PASSWORD=
FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS=
FRAMATEX_EMAIL_DAILY_RECIPIENT_LIMIT=50
FRAMATEX_EMAIL_MESSAGES_PER_MINUTE=3
```

## Gmail SMTP

1. Utiliser une boîte professionnelle explicitement autorisée.
2. Activer la validation en deux étapes sur le compte Google.
3. Créer un mot de passe d'application Google dédié à FRAMATEX.
4. Placer ce mot de passe dans `FRAMATEX_SMTP_PASSWORD` du `.env` local. Ne jamais utiliser le mot de passe principal du compte.
5. Démarrer avec `FRAMATEX_EMAIL_MODE=test_real` et renseigner une adresse contrôlée dans `FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS`.
6. Dans **Messagerie > Paramètres**, vérifier que le secret est indiqué « configuré (masqué) », puis cliquer sur **Tester la connexion**. Ce test authentifie la boîte mais n'envoie aucun message.
7. Envoyer un unique message vers l'adresse autorisée. Contrôler l'état `Accepté par SMTP` et la réception réelle dans la boîte de test.
8. Ne passer à `FRAMATEX_EMAIL_MODE=real` qu'après validation organisationnelle. Les règles automatiques restent inactives tant que leur interrupteur individuel et `FRAMATEX_EMAIL_AUTOMATION_ENABLED=1` ne sont pas tous deux activés.

`test_real` refuse tout destinataire absent de la liste d'autorisation, y compris en CC ou CCI. `real` ne doit être activé que sur le poste local autorisé.

## Recette réelle finale autorisée

Ces deux tests ne doivent être lancés qu'après avoir configuré localement le mot de passe d'application et l'adresse réelle du Client dans `FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS`.

### Test A — message manuel

1. Conserver `FRAMATEX_EMAIL_MODE=test_real` et redémarrer FRAMATEX.
2. Ouvrir **Messagerie > Nouveau message** et sélectionner le Client existant autorisé.
3. Saisir l'objet `Test de messagerie FRAMATEX`, rédiger un texte libre, prévisualiser puis envoyer.
4. Vérifier dans FRAMATEX l'état **Accepté par SMTP** ; cela ne prouve pas encore la livraison.
5. Vérifier personnellement la réception dans la boîte Outlook, Gmail ou autre du Client avant de conclure que le test est reçu.

### Test B — événement automatique

1. Activer explicitement l'interrupteur global puis la règle **Confirmation de commande** seulement.
2. Depuis le compte Client autorisé, déposer une nouvelle demande de test.
3. L'accepter depuis FRAMATEX et créer le Dossier Jaune.
4. Vérifier qu'une seule ligne d'outbox existe pour cet événement, puis qu'elle passe à **Accepté par SMTP**.
5. Vérifier personnellement la réception côté Client. Désactiver ensuite la règle si les automatisations ne doivent pas rester actives.

Aucun de ces deux envois réels n'a été exécuté pendant la recette automatisée.

## Démarrage et arrêt

Le démarrage normal reste :

```powershell
.\scripts\start_windows.cmd
```

Le superviseur lance le serveur web et un worker email séparé. Il garantit un seul worker initial, surveille son arrêt et effectue au maximum trois redémarrages contrôlés. `Ctrl+C` arrête les deux processus. Les sorties sont séparées dans le dossier `logs` du stockage FRAMATEX.

Pour désactiver temporairement le worker sans perdre la file :

```dotenv
FRAMATEX_EMAIL_WORKER_ENABLED=0
```

La suspension depuis l'interface est préférable pour une intervention courte : les messages restent persistants dans PostgreSQL.

## Récupération Git sans écraser des changements locaux

```powershell
git status --short
git stash push -u -m "sauvegarde locale avant messagerie"
git fetch origin
git switch feat/email-messaging-automation
git pull --ff-only origin feat/email-messaging-automation
git stash pop
```

Résoudre explicitement tout conflit après `stash pop`. Ne jamais exécuter de remise à zéro destructive sur un poste contenant des corrections locales.
