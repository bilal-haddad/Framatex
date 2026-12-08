# Corrections de stabilité gratuites et autonomes — rapport

Branche `fix/claude-industrial-stability`, créée depuis `feat/intelligent-faq-rag` @ `3078856`.
Aucune branche de Codex modifiée, aucune donnée réelle utilisée, aucune dépense, aucun service externe
ajouté, aucun engagement pris au nom de FRAMATEX. FAQ, RAG et intelligence documentaire non touchés.

| Lot | Commit | Contenu |
|---|---|---|
| A | `d6cc7a3` | Passeport QR : second scan, retour, messages d'erreur, contraste, actualisation, origine, renommage |
| B | `51a440b` | Sécurité hors hébergement, recettes périmées corrigées, recettes navigateur en CI gratuite |
| C | `264e422` | Sauvegarde locale : état, garde-fous, planification facultative désactivée |
| D | `1e4bfb7` | Nom local facultatif `framatex.local` (mDNS), index de documentation |
| — | `51be286`, `80009af`, `fd2226a` | Régressions et recette instable trouvées par la batterie, corrigées (voir §2) |
| E | _ce rapport_ | Rapport, réévaluation |

## 1. Corrections

### Passeport QR (audit F2 à F6, P0-1, P0-2, P0-4, P1-3)

- **Second scan dans le même onglet** : nouveau module `static/history-navigation.js` (chargé en
  dernier). Chaque écran (`#/vue/…`, `#/launch/<id>`, `#/passport/<id>`) entre dans l'historique ;
  `hashchange` et `popstate` rouvrent l'écran demandé.
- **Bouton retour du téléphone et bouton « Retour » du passeport** : reviennent à l'écran précédent au
  lieu de quitter l'application (repli sur le tableau de bord si l'historique est vide).
- **Dossier inconnu, interdit, session expirée** : message explicite (« Dossier introuvable »,
  « Accès non autorisé », « Connexion requise », « momentanément indisponible »), `role="alert"`,
  bouton « Réessayer » seulement pour une panne, bouton « Retour au tableau de bord ». Un dossier
  restreint reste annoncé « introuvable » pour un collaborateur (le serveur ne révèle pas son existence).
- **Contraste** : référence de commande en blanc sur `#09263D` (> 4,5:1, mesuré par la recette, contre
  ≈ 1,3:1 avant).
- **Actualisation** : horodatage « Actualisé à HH:MM », bouton « Actualiser », rechargement automatique
  au retour sur l'onglet si les données ont plus de 30 s ; réponse API `Cache-Control: no-store`.
- **Adresse encodée dans le QR** : l'API indique `scope: local|network`. Une adresse de bouclage
  (`127.0.0.1`, `localhost`) déclenche un avertissement dans la fenêtre QR et la mention « Adresse
  locale » sur l'étiquette imprimable. Le lanceur Windows renseigne le port réellement réservé. L'en-tête
  `Host` n'est toujours pas utilisé (pas d'empoisonnement possible). _Écart avec la recommandation P0-4 :
  avertissement au lieu d'un refus, pour ne pas bloquer l'usage sur le poste lui-même._
- **Deux « passeports »** : la fiche d'intégrité d'une version s'appelle désormais « Intégrité de la
  version » ; « passeport » désigne seulement la fiche mobile de la commande.
- **Test téléphone gratuit sur Wi-Fi privé** conservé (`scripts\start_mobile_test.cmd`), inchangé par défaut.

### Sécurité indépendante de l'hébergement (P0-8, P1-2, P1-7)

- `/docs`, `/redoc`, `/openapi.json` fermés par défaut (`FRAMATEX_API_DOCS=1` pour les rouvrir en local).
- `/api/ready` : détail (moteur, disque, OCR, dernière sauvegarde) réservé au poste serveur lui-même ;
  depuis le réseau, seul l'état global.
- « Recette pilote » masquée du menu sauf `FRAMATEX_PILOT_FEEDBACK=1`.
- `artifacts/` retiré du dépôt et ignoré.

### Recettes et tests (P0-3, P0-9)

- Recettes périmées corrigées : `qa_platform_review.py` (adresse du QR, page de redirection),
  `validate_email_ui.py` (libellé de simulation).
- `validate_mobile_qr_passport.py` réécrite sur **backend réel PostgreSQL isolé** : administrateur,
  collaborateur limité à un sous-dossier, dossier restreint, utilisateur non connecté ; 390 et 430 px.
- Workflow GitHub Actions gratuit `.github/workflows/ui-recettes.yml` : PostgreSQL 17 en service,
  Chromium du runner, 5 recettes clés, rapport conservé 7 jours.
- Tests de régression : `tests/test_industrial_stability.py`, compléments dans `tests/test_paper.py`
  et `tests/test_paper_frontend.cjs`.

### Sauvegarde locale (P0-6, partiellement)

- `last-backup.json` écrit à chaque exécution (réussie ou non), résumé dans `/api/ready` local.
- Avertissement si la destination est sur le disque des données ; refus d'un stockage non local.
- `scripts\schedule_backup_windows.cmd` : tâche quotidienne **désactivée par défaut**, activable par
  `-Enable`, sans mot de passe enregistré. Procédure : [BACKUP_RESTORE_LOCAL.md](BACKUP_RESTORE_LOCAL.md).

### Nom local lisible

Option mDNS `framatex.local`, désactivée par défaut, jamais bloquante ; QR toujours sur l'adresse IP.
Étude et limites : [LOCAL_NAME.md](LOCAL_NAME.md).

### Documentation (P1-6, partiellement)

[docs/README.md](README.md) désigne les documents de référence et classe le reste en historique, sans
rien supprimer.

## 2. Preuves

Environnement : conteneur Linux, PostgreSQL 16 local isolé, Chromium headless. Bases de recette créées
puis supprimées par chaque script ; comptes fictifs `@example.test` ; mots de passe générés à l'exécution,
jamais écrits.

| Preuve | Résultat |
|---|---|
| `pytest tests` (PostgreSQL) | **337 réussis**, 0 échec |
| Tests JavaScript `tests/*.cjs` | **23/23** fichiers réussis |
| `validate_mobile_qr_passport.py` (backend réel, 390 et 430 px, 3 profils) | **28/28** : contraste mesuré **15,48:1**, second scan, retour, actualisation, dossier inconnu, dossier restreint, changement de compte, 401 anonyme, aucun débordement, aucune erreur JS |
| Batterie complète de 23 recettes Chromium (deux passes complètes, puis reprises ciblées) | **22/23 réussies** sur le code final ; 1 échec préexistant hors périmètre (ci-dessous) |
| `demo_full_platform.py` (parcours admin, collaborateur, client ; migration rejouée) | 139/139 en passe 1 et sur 2 reprises ; 138/139 en passe 2 (intermittent, voir ci-dessous) |
| GitHub Actions (gratuit) `tests` et `recettes navigateur` | verts sur `51a440b`, `1e4bfb7`, `80009af` et `fd2226a` ([tests](https://github.com/bilal-haddad/Framatex/actions/runs/47954336431), [recettes navigateur](https://github.com/bilal-haddad/Framatex/actions/runs/47954336459)) |
| Sauvegarde / restauration sur bases isolées fictives | sauvegarde vérifiée, restauration 42/42 versions, refus d'écrasement, archive altérée détectée, stockage non local refusé |
| mDNS | `framatex.local` annoncé puis résolu par requête mDNS dans le conteneur |

### Régressions trouvées et corrigées pendant la recette

1. **Changement de compte** (`validate_costume_technician`) : après déconnexion, l'ancre `#/launch/<id>`
   du compte précédent rouvrait son dossier pour le compte suivant (403 en série). Corrigé en `51be286`
   (ancre effacée à la déconnexion) et ajouté à la recette QR.
2. **`validate_sessions_ui`** comparait l'URL exacte ; l'URL porte désormais l'ancre de vue. Assertion
   ajustée en `80009af` (même intention : l'utilisateur reste sur la plateforme).
3. **`validate_document_deletion_ui`, instable** (déjà sur la base : 1 échec sur 3) : après un dépôt de
   version, l'application rouvre la fiche du document et la recette recliquait la ligne en même temps.
   La recette attend désormais la fiche rouverte (`fd2226a`) : 5 réussites sur 5.

### Échec préexistant, non corrigé

`validate_unified_assistant_ui` attend le titre « Assistant de navigation » ; l'écran s'appelle « FAQ
intelligente » depuis le commit `a9b81c9` (travail FAQ de Codex). L'échec est **identique sur la base
`3078856`**. Hors périmètre (FAQ/RAG exclus) : à mettre à jour par Codex avec son lot.

### Instabilité préexistante, non corrigée

`demo_full_platform.py`, étape « KPI réels… cliquables » : le clic sur « Tableau de bord » dans la barre
latérale dépasse parfois 30 s (1 exécution sur 4 sur le code final, 1 sur 2 sur la base `3078856`,
machine chargée par des recettes en parallèle). Cause non établie ; à surveiller, non comptée comme réussie.

## 3. Limites restantes

- **Non validé sur matériel réel** : scan par un vrai téléphone, impression d'étiquettes, résolution
  `framatex.local` sur le Wi-Fi de FRAMATEX (multicast, isolation client), scripts PowerShell de
  planification et de sauvegarde sur un poste Windows.
- **Non traité, dépend de FRAMATEX** : service Windows permanent (P0-5), HTTPS et reverse proxy (P0-7),
  hébergement, nom définitif, formats `.xls/.xlsm/.msg/.tif` (P0-10, question Q2), ORLI réel (P0-11),
  validation Windows native (P0-12), conformité 09-08 et CNDP (P0-13 à P0-15).
- **Recette mobile en HTTP** sur le Wi-Fi privé : identifiants en clair pendant la recette ; HTTPS
  volontairement non imposé tant que l'hébergement n'est pas décidé.
- **Front-end** : le module d'historique s'ajoute à la chaîne de surcharges globales existante ; la
  dette (33 scripts globaux, dix feuilles CSS) reste entière (P1-8).
- Assistants multiples (P1-1), quota Gemini (P1-4), mesure de la classification (P1-5), antivirus : inchangés.

## 4. Réévaluation de l'audit

Seuls les points corrigés **et** prouvés par un test automatisé ou une recette sur backend réel changent
de note. Ce qui n'a été exécuté ni sur Windows ni sur téléphone réel ne gagne rien.

### Défauts de l'audit

| Point | Avant | Maintenant | Preuve |
|---|---|---|---|
| F2 second scan, P1-3 retour mobile | défaut | **corrigé** | recette QR backend réel (Chromium émulant un iPhone) |
| F3 dossier inconnu / interdit | défaut | **corrigé** | recette QR, tests API |
| F4 contraste 1,3:1 | défaut | **corrigé** (15,48:1) | recette QR |
| F5 origine `127.0.0.1` | défaut | **atténué** : avertissement, pas de refus | tests API ; étiquette non imprimée |
| F6 deux « passeports » | confusion | **corrigé** | recette QR, tests JS |
| P0-3 recettes périmées | échec | **corrigé** | batterie complète |
| P0-6 sauvegardes non planifiées | absent | **préparé, non validé** | scripts PowerShell jamais exécutés sur Windows |
| P0-8 `/docs` public | faible | **corrigé** | test 404 |
| P0-9 recettes hors CI | absent | **corrigé** | GitHub Actions verts |
| `/api/health/ready` public | faible | **corrigé** | test depuis une IP du réseau |
| P1-2 « Recette pilote » visible | défaut | **corrigé** (masquée par défaut) | test |
| P1-6 documentation | 88 fichiers | **atténué** : index, rien d'archivé | — |
| P1-7 `artifacts/` versionné | défaut | **corrigé** | — |
| P0-5, P0-7, P0-10 à P0-15 | ouverts | **inchangés** | dépendent de FRAMATEX |

### Notes par domaine

| Domaine | Poids | Audit | Maintenant | Justification |
|---|---:|---:|---:|---|
| Adéquation au besoin | 15 | 10 | 10 | Aucun utilisateur FRAMATEX, ORLI et formats inchangés |
| Fonctionnalités et fiabilité | 20 | 14 | 15 | Défauts QR corrigés et prouvés sur backend réel ; classification inchangée |
| Expérience utilisateur et mobile | 15 | 9 | 10,5 | Retour, contraste, messages, libellés ; menu dense et trois assistants restent ; **aucun téléphone physique** |
| Sécurité applicative | 15 | 12 | 12,5 | Docs et disponibilité fermées ; HTTP en recette mobile et absence d'antivirus restent |
| Conformité 09-08 | 5 | 1 | 1 | Rien de fait (hors périmètre) |
| Maintenabilité | 10 | 5 | 5,5 | Dépôt nettoyé, index de documentation ; un module global de plus dans la chaîne de surcharges |
| Tests et preuves | 10 | 7,5 | 8,5 | Recettes navigateur en CI, recette mobile réelle ; rien sur pièces ni appareils réels |
| Exploitation et déploiement | 10 | 5,5 | 6 | Garde-fous et état de sauvegarde prouvés ; planification Windows **non exécutée**, pas de service, pas d'HTTPS |
| **Total** | **100** | **64** | **69** | |

### Verdicts

- **Soutenance académique : OUI.** Les trois défauts visibles signalés par l'audit sont corrigés et prouvés.
- **Pilote interne chez FRAMATEX : OUI, sous conditions, inchangé.** Restent bloquants : service Windows
  (P0-5), HTTPS (P0-7), essai réel de la sauvegarde planifiée sur le poste (P0-6), validation Windows
  native (P0-12), formats (P0-10) et ORLI (P0-11) selon les réponses de FRAMATEX.
- **Production industrielle : NON, inchangé.** Hébergement, exploitation, conformité 09-08/CNDP et mesures
  sur données réelles relèvent de décisions de FRAMATEX.
