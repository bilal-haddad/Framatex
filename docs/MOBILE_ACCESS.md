# Accès à FRAMATEX depuis l'ordinateur et l'iPhone (Wi-Fi privé, mode normal)

Gratuit, sans hébergement externe, sans domaine, sans tunnel. Le fichier `.env`, la base PostgreSQL, les
comptes, les documents, Gemini, Gmail, la FAQ, l'OCR et l'intelligence documentaire ne sont **pas modifiés** :
l'accès réseau change seulement l'écoute du serveur, l'adresse encodée dans les QR et active HTTPS.

## Trois modes de lancement

| Mode | Commande (PowerShell, à la racine du dépôt) | Usage |
|---|---|---|
| Ordinateur seul (actuel) | `.\scripts\start_windows.cmd` | Inchangé. Les QR sont alors annoncés « indisponibles sur téléphone ». |
| **Ordinateur + téléphone** | `.\scripts\start_network_windows.cmd` | Mode normal sur le Wi-Fi privé, HTTPS, `https://framatex.local`. Désactivé tant qu'on ne le lance pas. |
| Démonstration isolée (outil interne) | `.\scripts\start_windows.cmd -Demo` · `.\scripts\start_mobile_test.cmd -Demo` | Base et stockage de démonstration séparés. |

Arrêt : `Ctrl+C` dans la fenêtre (l'accès réseau se ferme immédiatement).

## Première mise en service (une seule fois)

1. Mettre à jour les dépendances dans le venv habituel : `python -m pip install -r requirements.txt`
   (ajoute seulement `zeroconf` et `cryptography`, gratuits ; `cryptography` était déjà présent via Google).
2. Connecter le PC au Wi-Fi de confiance et vérifier qu'il est classé **Réseau privé**
   (Paramètres Windows > Réseau et Internet > Wi-Fi > propriétés > « Réseau privé »).
3. Lancer : `.\scripts\start_network_windows.cmd -TrustCertificate`
   - le script crée l'autorité « FRAMATEX Réseau privé » et le certificat du poste dans
     `%LOCALAPPDATA%\FRAMATEX\certificats` (jamais dans le dépôt) ;
   - Windows demande de confirmer l'installation du certificat pour votre compte : répondre **Oui** ;
   - au premier démarrage, Windows peut demander d'autoriser Python : cocher **Réseaux privés uniquement**.
4. La console affiche l'adresse (`https://framatex.local`), l'adresse de repli (`https://192.168.x.y`) et
   l'empreinte SHA-256 du certificat. Les lancements suivants : `.\scripts\start_network_windows.cmd`.

Sans certificat approuvé sur le PC, le script **refuse de démarrer** l'accès réseau (aucune donnée servie).

## Installer le certificat sur l'iPhone (une seule fois)

1. Transférer `%LOCALAPPDATA%\FRAMATEX\certificats\framatex-ca.cer` sur l'iPhone : par e-mail à vous-même
   (pièce jointe, ouverte dans l'app Mail) ou via iCloud Drive (app Fichiers). Ce fichier est **public** :
   il ne contient aucune clé ni aucun mot de passe.
2. Ouvrir le fichier : « Profil téléchargé ».
3. Réglages > Général > **VPN et gestion de l'appareil** > « FRAMATEX Réseau privé » > **Installer**.
   Avant d'installer, « Plus de détails » affiche l'empreinte SHA-256 : elle doit être identique à celle
   affichée dans la console Windows.
4. Réglages > Général > Informations > **Réglages des certificats** > activer la confiance totale pour
   « FRAMATEX Réseau privé ». (Étape obligatoire sur iOS pour un certificat installé manuellement.)

Ne jamais « continuer malgré l'avertissement » de Safari : si un avertissement apparaît, le certificat
n'est pas (ou plus) installé ; reprendre les étapes ci-dessus.

## Utiliser FRAMATEX sur l'iPhone

1. iPhone et PC sur le **même Wi-Fi privé**, accès réseau démarré sur le PC.
2. Ouvrir `https://framatex.local` dans Safari, ou scanner un QR de commande avec l'appareil photo.
3. Se connecter avec son compte habituel : le scan ouvre directement le passeport numérique de la commande.
   Seules les informations autorisées par les habilitations du compte sont affichées.
4. « Actualiser » sur le passeport recharge les données modifiées depuis l'ordinateur.

## Adresse sans « :8000 »

Le mode réseau utilise le port **443**, port standard du HTTPS : l'adresse est simplement
`https://framatex.local`, sans droit administrateur ni modification du système. Si un autre logiciel occupe
déjà ce port, le port suivant libre est utilisé et affiché (ex. `https://framatex.local:444`) ; les QR
suivent automatiquement. Option : `-Port 8443`.

## Si le nom `framatex.local` n'est pas reconnu

- Utiliser l'adresse de repli affichée dans la console (`https://192.168.x.y`) : elle est couverte par le
  même certificat.
- Android ne reconnaît pas toujours les noms `.local` : lancer avec `-QrAddress ip` pour encoder l'adresse IP
  dans les QR. Les étiquettes imprimées avec une IP devront être réimprimées si la box attribue une autre
  adresse au PC (le certificat, lui, est renouvelé automatiquement sans réinstallation sur les téléphones).
- Certains points d'accès isolent les appareils entre eux (« isolation client », Wi-Fi invité) : le
  téléphone ne voit alors pas le PC. Utiliser le Wi-Fi principal de confiance.
- Autre nom : `-LocalName atelier` donne `https://atelier.local` (certificat régénéré automatiquement).

## Sécurité conservée

- HTTPS obligatoire sur le réseau ; HTTP en clair refusé sur ce port ; cookie de session `Secure`,
  `HttpOnly`, `SameSite=Strict` ; en-tête HSTS.
- Connexion et habilitations inchangées ; le QR contient seulement l'adresse du passeport de la commande
  (aucun mot de passe, jeton ni donnée confidentielle) et ne donne aucun droit.
- L'autorité de certification est limitée aux noms `.local`, à `localhost` et aux adresses privées :
  même copiée, elle ne peut pas usurper un site Internet. Sa clé privée reste dans votre profil Windows.
- PostgreSQL reste en écoute locale. Écoute réseau seulement sur un Wi-Fi classé « Privé ».

## Retirer l'accès

- iPhone : Réglages > Général > VPN et gestion de l'appareil > « FRAMATEX Réseau privé » > Supprimer.
- Windows : `certmgr.msc` > Autorités de certification racines de confiance > Certificats >
  « FRAMATEX Réseau privé » > Supprimer ; puis supprimer `%LOCALAPPDATA%\FRAMATEX\certificats`.
- Il suffit de ne plus lancer `start_network_windows.cmd` : `start_windows.cmd` reste en accès poste seul.

## Vérifié / non vérifié

- Vérifié automatiquement (Linux, `scripts/validate_network_access.py`, aussi dans GitHub Actions) : vrai
  superviseur en HTTPS sur toutes les interfaces, résolution mDNS de `framatex.local`, chaîne de confiance et
  contraintes de nom, refus sans certificat installé, QR, connexion, second scan, actualisation, commande
  restreinte refusée, cookie `Secure`, adresse sans port sur 443.
- **Non vérifié physiquement** : iPhone réel (installation du profil, appareil photo, Safari), pare-feu et
  résolution `.local` sous Windows sur votre poste, Wi-Fi de FRAMATEX. Scripts PowerShell non exécutés ici.
