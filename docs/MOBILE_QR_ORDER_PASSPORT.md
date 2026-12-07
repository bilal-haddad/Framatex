# Passeport numérique de commande par QR

Le QR contient seulement une URL stable vers `/espace-framatex#/passport/<UUID>` : aucun champ, jeton ou droit n'est encodé. La connexion et les habilitations serveur sont toujours vérifiées avant la restitution actualisée depuis PostgreSQL.

## Recette Windows locale sur téléphone

1. Connecter le PC et le téléphone au même Wi-Fi privé.
2. Depuis PowerShell à la racine du dépôt : `.\scripts\start_mobile_test.cmd -Demo` (`-Demo` est obligatoire et utilise `FRAMATEX_PG_DEMO_DATABASE` / `FRAMATEX_DEMO_DATA_DIR`).
3. Accepter, si Windows l'affiche, l'autorisation **Python sur réseaux privés uniquement** ; ne jamais autoriser les réseaux publics.
4. Ouvrir l'adresse affichée sur le téléphone, se connecter, puis scanner le QR depuis le Dossier Jaune.
5. `Ctrl+C` ferme le serveur et l'accès LAN. PostgreSQL reste en écoute locale ; `.env` n'est jamais modifié.

Le lanceur sélectionne uniquement une IPv4 d'interface active classée **Privé** et reliée à une passerelle. Il force les emails en simulation, désactive les automatisations, Gemini conversationnel et Gemini documentaire pour sa seule session, même si `.env` contient d'autres valeurs. Il ne désactive pas le pare-feu, ne crée aucun tunnel public et ne modifie pas les données existantes. Si le port demandé est occupé, le runtime choisit le suivant et réécrit l'origine publique avant de lancer le worker : le port affiché et celui encodé dans les QR restent donc identiques au port réellement ouvert.

## Limites de validation

Les tests automatisés couvrent le lien QR, l'authentification, le filtrage d'accès et le rendu mobile. Un téléphone physique et son pare-feu Windows ne sont pas accessibles dans la CI : leur recette doit être faite avec les étapes ci-dessus.
