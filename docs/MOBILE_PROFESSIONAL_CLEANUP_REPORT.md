# Accès mobile en mode normal et interface professionnelle — rapport

Branche `fix/final-mobile-professional-cleanup`, créée depuis `integration/framatex-final-stable` @ `3d45ae7`.
Aucune dépense, aucun hébergement externe, aucun tunnel ; `.env`, données, Gemini et Gmail non modifiés.

## Corrections

| # | Demande | Réalisé |
|---|---|---|
| 1 | QR inutilisable (`http://127.0.0.1:8000`) | En mode réseau, le QR encode `https://framatex.local/espace-framatex#/passport/<commande>` (ou l'IP avec `-QrAddress ip`). Le serveur écoute réellement sur le Wi-Fi privé (preuve : recette réseau). Sans accès réseau, le QR est annoncé « indisponible sur téléphone » au lieu d'imprimer un QR inutilisable. |
| 2 | Téléphone sans mode démo | `scripts\start_network_windows.cmd` : mode normal, facultatif, désactivé par défaut, HTTPS obligatoire, refus tant que le PC ne fait pas confiance au certificat. Modes poste seul et démonstration conservés. |
| 3 | `framatex.local`, sans `:8000` | Nom annoncé en mDNS ; port 443 (standard HTTPS) donc `https://framatex.local`. Repli : adresse IP couverte par le même certificat, port suivant si 443 est occupé. |
| 4–6 | Interface sans mention technique | Fenêtre QR, étiquette, libellés d'outils, landing, journal. Parcours automatique de 88 écrans : 0 mention (67 sur la version de départ). Les opérations réellement simulées (messagerie en simulation, aperçu de partage) restent signalées comme telles. |
| — | Correctifs repris | Ancre effacée à la déconnexion (le compte suivant ne rouvrait plus le dossier du précédent), deux recettes stabilisées : absents de la branche d'intégration. |

Procédure complète : [MOBILE_ACCESS.md](MOBILE_ACCESS.md).

## Preuves

| Vérification | Résultat |
|---|---|
| Tests Python (PostgreSQL) | 342 réussis |
| Tests JavaScript | 23/23 |
| Recette accès réseau HTTPS (superviseur réel, mDNS, TLS, téléphone émulé) | 17/17 sur le port 443 et sur 8443 |
| Recette QR et passeport mobile | 28/28 |
| Recette interface professionnelle | 88 écrans, 0 mention technique, 0 erreur JavaScript |
| Recette plateforme (qa_platform_review) | 96/96 |
| Recette mémoire métier | 13/13 |
| Démonstration complète de la plateforme | 139/139 |
| Autres recettes Chromium | 18 sur 19 réussies |

Consigne des règles d'exemple : « Démonstration : contrôle humain requis. » devient « Contrôle humain requis
avant validation. » ; la validation humaine reste obligatoire.

Défauts antérieurs, non introduits ici et présents à l'identique sur `integration/framatex-final-stable` :
- `validate_unified_assistant_ui` attend le titre « Assistant de navigation », l'écran affiche « FAQ intelligente ».
- `demo_full_platform` : délai intermittent sur le clic du tableau de bord ; une relance passe.

## Limites à vérifier physiquement

- iPhone réel : installation du profil, confiance totale, appareil photo, Safari (simulé ici par Chromium
  en émulation iPhone faisant confiance à l'autorité FRAMATEX).
- Windows : scripts PowerShell (`start_network_windows`, import du certificat, choix de l'interface Wi-Fi,
  autorisation du pare-feu, port 443 libre, résolution `.local` par le PC) non exécutés dans ce lot.
- Wi-Fi de l'entreprise : multicast mDNS et absence d'isolation client.
- Android : résolution `.local` variable (option `-QrAddress ip`).
- Aucune vérification avec vos vraies données, vos comptes, votre Gemini ni votre Gmail : seuls les tests
  automatiques (données fictives, Gemini et e-mails en simulation) ont été exécutés.
