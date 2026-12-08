# Nom local lisible (`framatex.local`) — étude et option gratuite

Statut : **disponible en mode normal** via `scripts\start_network_windows.cmd` (HTTPS, `https://framatex.local`, voir [MOBILE_ACCESS.md](MOBILE_ACCESS.md)) ; désactivé tant que ce mode n'est pas lancé. Ni achat de domaine, ni DNS d'entreprise,
ni tunnel public, ni hébergement Internet. Aucune décision d'hébergement n'est prise ici.

## Problème

Sur le Wi-Fi privé, le téléphone ouvre aujourd'hui une adresse du type `http://192.168.1.20:8000/`.
Elle fonctionne mais elle n'est pas lisible et change si le routeur attribue une autre adresse au poste.

## Solutions gratuites étudiées

| Solution | Coût | Droits admin | Appareils | Retenue |
|---|---|---|---|---|
| **mDNS / Bonjour** (`<nom>.local` annoncé par le poste lui-même) | 0 | Non (règle pare-feu « réseau privé » déjà demandée pour Python) | Windows 10/11, macOS, iOS : oui. Android : selon version et navigateur | **Oui, en option** |
| Fichier `hosts` sur chaque appareil | 0 | Oui, sur chaque poste ; impossible sur téléphone sans root | PC seulement | Non (manuel) |
| Réservation DHCP + nom dans la box | 0 | Accès à la box de l'entreprise | Tous | Décision FRAMATEX (réseau d'entreprise) |
| DNS interne d'entreprise | 0 à n | Service informatique | Tous | Décision FRAMATEX |
| Domaine public + tunnel | Payant / exposé | — | — | **Exclu** |

## Mise en œuvre retenue

- `scripts/local_name.py` annonce `<nom>.local → IP privée du poste` grâce à la bibliothèque
  `zeroconf` (LGPL-2.1, pure Python, déjà dans `requirements.txt`), pendant la recette uniquement.
- Garde-fous : nom limité à lettres, chiffres et tirets (40 caractères max.) ; annonce refusée pour une
  adresse publique ou de bouclage ; échec de l'annonce (module absent, nom déjà pris, interface
  indisponible) = simple message, **le serveur démarre quand même sur l'adresse IP**.
- L'annonce cesse à l'arrêt du serveur (Ctrl+C).
- Les QR codes restent encodés **avec l'adresse IP** (`FRAMATEX_PUBLIC_BASE_URL`), car Android ne
  résout pas toujours `.local` : le nom est un confort, jamais un prérequis.

```powershell
scripts\start_mobile_test.cmd                       # comportement actuel, inchangé
scripts\start_mobile_test.ps1 -LocalName framatex   # ajoute http://framatex.local:8000/
```

Essai manuel isolé (sans serveur FRAMATEX) :

```powershell
python scripts\local_name.py --name framatex --ip 192.168.1.20 --port 8000
```

## Ce qui a été vérifié — et ce qui ne l'a pas été

- Vérifié (conteneur Linux) : annonce publiée puis résolue par une requête mDNS (`AddressResolver`),
  validation des noms et des adresses, retour `None` sans option, message sans blocage pour un nom
  invalide ou une adresse publique (tests `tests/test_industrial_stability.py`).
- **Non vérifié** : résolution depuis de vrais téléphones et PC sur le Wi-Fi de FRAMATEX, comportement
  des points d'accès qui filtrent le multicast (isolation client), pare-feu Windows du poste réel.
  À tester lors d'une recette sur place avant toute communication du nom aux utilisateurs.

## Si FRAMATEX souhaite un nom définitif

Un nom stable pour tous les appareils relève du réseau d'entreprise (réservation DHCP et entrée DNS
interne, ou nom attribué par la box). C'est une décision et une configuration de FRAMATEX, hors de ce
lot ; HTTPS devra alors être traité avec l'hébergement retenu.
