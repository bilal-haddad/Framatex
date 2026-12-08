# Passeport numérique de commande par QR

> **Utilisation réelle en mode normal (ordinateur + iPhone, HTTPS, `https://framatex.local`) : voir
> [MOBILE_ACCESS.md](MOBILE_ACCESS.md).** La procédure ci-dessous décrit la recette sur base de démonstration.

Le QR contient seulement une URL stable vers `/espace-framatex#/passport/<UUID>` : aucun champ, jeton ou droit n'est encodé. La connexion et les habilitations serveur sont toujours vérifiées avant la restitution actualisée depuis PostgreSQL.

## Recette Windows locale sur téléphone

1. Connecter le PC et le téléphone au même Wi-Fi privé (recette gratuite, aucun tunnel ni service externe).
2. Depuis PowerShell à la racine du dépôt : `.\scripts\start_mobile_test.cmd -Demo` (`-Demo` est obligatoire et utilise `FRAMATEX_PG_DEMO_DATABASE` / `FRAMATEX_DEMO_DATA_DIR`).
3. Accepter, si Windows l'affiche, l'autorisation **Python sur réseaux privés uniquement** ; ne jamais autoriser les réseaux publics.
4. Ouvrir l'adresse affichée sur le téléphone, se connecter, puis scanner le QR depuis le Dossier Jaune.
5. `Ctrl+C` ferme le serveur et l'accès LAN. PostgreSQL reste en écoute locale ; `.env` n'est jamais modifié.

Le lanceur sélectionne uniquement une IPv4 d'interface active classée **Privé** et reliée à une passerelle. Il force les emails en simulation, désactive les automatisations, Gemini conversationnel et Gemini documentaire pour sa seule session, même si `.env` contient d'autres valeurs. Il ne désactive pas le pare-feu, ne crée aucun tunnel public et ne modifie pas les données existantes. Si le port demandé est occupé, le runtime choisit le suivant et réécrit l'origine publique avant de lancer le worker : le port affiché et celui encodé dans les QR restent donc identiques au port réellement ouvert.

## Limites de validation

Les tests automatisés couvrent le lien QR, l'authentification, le filtrage d'accès et le rendu mobile. Un téléphone physique et son pare-feu Windows ne sont pas accessibles dans la CI : leur recette doit être faite avec les étapes ci-dessus.

## Corrections de stabilité (branche `fix/claude-industrial-stability`)

- **Second scan dans le même onglet** : `static/history-navigation.js` écoute `hashchange` et `popstate` ; un
  nouveau QR ouvert dans un onglet déjà connecté affiche bien le nouveau dossier.
- **Bouton retour du téléphone** : chaque écran principal reçoit une adresse (`#/vue/<vue>`, `#/launch/<uuid>`,
  `#/passport/<uuid>`) ; le retour revient à l'écran précédent de l'application. Bouton « ← » sur le passeport.
- **Messages explicites** : dossier introuvable (404), accès non autorisé (403), session expirée (401), serveur
  indisponible — jamais l'écran précédent. Un dossier restreint répond 404 à un collaborateur non habilité :
  le message « Dossier introuvable » ne révèle pas son existence.
- **Actualisation** : API `Cache-Control: no-store` ; heure « Actualisé à » ; rechargement automatique au
  retour sur l'onglet si l'affichage date de plus de 30 s, et après restauration de la page par le navigateur.
- **Lisibilité** : référence de commande en blanc sur bleu nuit (contraste mesuré ≥ 4,5:1 par la recette).
- **Adresse encodée** : l'API `paper-link` renvoie `origin` et `scope` (`local` pour 127.0.0.1/localhost,
  `network` sinon) ; l'étiquette affiche un avertissement en portée locale. En mode poste unique, le lanceur
  Windows encode le port réellement ouvert (et non 8000 par défaut). Le Host de la requête n'est jamais utilisé.
- **Vocabulaire** : « passeport » désigne uniquement la fiche mobile du QR ; la fiche d'empreinte d'un document
  s'appelle « Intégrité de la version ».

## Recette automatisée (vrai backend)

`scripts/validate_mobile_qr_passport.py` démarre un serveur sur une base PostgreSQL de recette isolée
(`FRAMATEX_RECETTE_DATABASE_URL`), crée des comptes et dossiers fictifs, puis vérifie au téléphone émulé
(390 et 430 px) les 27 points ci-dessus, dont le profil collaborateur restreint et le refus sans session.
Captures et rapport dans `--output` (par défaut `data/mobile-qr-passport`, non versionné).
