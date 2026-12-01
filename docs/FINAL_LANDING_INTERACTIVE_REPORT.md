# FRAMATEX — Landing interactive : rapport final

**Options validées** : A1 (en-tête sur deux niveaux), B1 (hero bleu nuit à courbe), B3 (parallaxe) et,
pour la présentation des deux espaces, « option 1 » (deux cartes visuelles).

**Ajustements demandés après revue**, tous appliqués :

- les deux boutons du hero et les raccourcis sous le hero sont retirés ;
- le portrait du hero est remplacé ;
- l'en-tête est rendu plus attrayant (icônes, typographie, style).

Les maquettes 01 et 02 ont servi de références de composition. Elles ne sont pas intégrées.

## 1. Base Git et préservation

- **Base** : `origin/feat/gmail-api-oauth`, commit `a88428fa8f70821f1e9e11cd6c5e60280a7c34eb`.
  - C'est la branche la plus récente.
  - Elle contient `feat/advanced-conversational-business-intelligence` (`e23dc278`) et
    `feat/landing-savoir-faire` (`b62ab5b`) : vérifié par `git merge-base --is-ancestor`.
  - Sa CI Gmail est en succès (runs 46611231907 et 46611209304).
  - Historique linéaire, aucun conflit.
- **Branche livrée** : `design/final-landing-interactive`.
- **Non modifiés** : `main`, les secrets, `.env`, les API, migrations, PostgreSQL, SMTP/Gmail OAuth,
  Gemini, chatbot, assistant, OCR, mémoire métier, habilitations, stockage, synchronisation et espaces
  internes.
- **Fichiers modifiés** :
  - `static/landing/index.html`, `landing.css`, `landing.js` ;
  - `static/landing/hero-costume-*` ;
  - `static/landing/savoir-faire/bandeau-atelier-*` et `SOURCES.md` ;
  - `static/brand/icons/landing-sprite.svg`, `static/brand/logo-framatex-plaque-*` ;
  - tests et recettes de la landing ;
  - documentation et captures.

## 2. Réalisé

### En-tête (A1, retravaillé)

**Barre supérieure bleu nuit**, en dégradé discret :

- « Villeneuve-d'Ascq — France » et « Casablanca — Maroc », avec l'icône Phosphor map-pin ;
- le téléphone France et contact@framatex.net. Ces coordonnées viennent du pied de page de
  framatex.net et figurent déjà dans notre pied de page.

**Barre principale blanche** :

- le logo officiel, suivi de la mention « Portail documentaire » séparée par un filet cyan ;
- quatre liens avec icônes Phosphor : dossier, ciseaux, équipe, poignée de main. Leur fond se teinte au
  survol et pour la section active ;
- deux accès, vers les parcours existants :
  - « Espace Client » : pastille porte-documents, bouton en contour, vers `/espace-client` ;
  - « Espace FRAMATEX » : pastille cadenas, bleu en dégradé avec ombre, vers `/espace-framatex`.

**Comportement** :

- section active soulignée en cyan (`aria-current="location"`) ;
- au défilement, la barre supérieure se replie, la hauteur passe de 82 à 64 px et un filet cyan apparaît ;
- menu mobile au toucher (fermeture par Échap), avec les icônes et les deux accès ;
- en-tête fixe au-dessus d'un espace réservé constant : le contenu n'est jamais décalé (§ 4).

### Hero (B1 + B3, ajusté)

- Panneau bleu nuit, grande courbe SVG avec un liseré cyan dessiné au chargement.
- Photographie officielle de framatex.net à droite : un costume beige sur mesure devant un bardage en
  bois. Elle remplace le portrait.
- Titre « Vos commandes. Vos documents. Un seul espace. » et sous-titre validé, sans boutons.
- Les accès restent disponibles dans l'en-tête et dans la section des espaces.
- Animations :
  - révélation des titres ligne par ligne ;
  - zoom lent et unique de la photo ;
  - parallaxe de la photo sur ordinateur avec pointeur fin seulement ;
  - aucune inclinaison au pointeur.
- Sans JavaScript, tout reste visible.

### Choisissez votre espace (option 1)

- Deux cartes de même taille, côte à côte, empilées en dessous de 900 px.
- Photos officielles sous un voile bleu nuit.
- Icônes Phosphor : briefcase, building-office, check-circle, lock-simple.
- Textes validés repris, aucun logo répété sur les cartes.
- Effets :
  - révélation successive des deux cartes, avec un masque sur l'image ;
  - au survol ou au focus : zoom de l'image, voile allégé, carte levée de 4 px, chevron animé ;
  - le texte et les boutons restent immobiles. Les boutons sont alignés en bas des cartes.

### Transitions entre sections

- Les titres se révèlent par un masque après le sur-titre, dont le filet se dessine.
- L'image de l'équipe se révèle par un masque latéral, puis le texte suit.
- Les cartes savoir-faire et les chiffres apparaissent en cascade ; les compteurs ne jouent qu'une fois.
- La teinte de fond s'installe à l'arrivée des sections.
- Les entrées se font à plat : la rotation de 2° qui existait est supprimée.
- Aucun blocage du défilement et aucune boucle ajoutée. Le dossier 3D, le tissu animé, le carrousel et
  le partenariat sont conservés.
- `prefers-reduced-motion` neutralise toutes ces animations.

### Effets « l'image rétrécit » au défilement (ajout après revue)

- **Hero (ordinateur)** : en descendant, la photo se réduit jusqu'à 83 % de sa taille et devient une carte
  arrondie (rayon jusqu'à 30 px, ombre), pendant que la courbe s'efface. Elle reprend sa taille en remontant.
- **Sections** : les images entrent agrandies dans leur cadre (126 à 132 %) et rétrécissent jusqu'à leur taille
  normale en montant dans l'écran. Concernés : photo de « Notre solution », photo de l'équipe (dont le cadre
  passe aussi de 92 à 100 % avec des coins arrondis), cartes savoir-faire et cartes des deux espaces.
- **Mise en œuvre** : progression calculée dans la boucle d'animation existante (`--hero-progress`, `--zoom`),
  sans bibliothèque. Sans JavaScript ou en mouvement réduit, les images restent à leur taille normale.

## 3. Photos, logos et droits

| Usage | Fichier | Source | Droits |
|---|---|---|---|
| Hero | `hero-costume-{960,1600}.{avif,webp,jpg}` | framatex.net `2026/02/…-produits-finis-2.jpg` (costume beige) | Réutilisation confirmée par FRAMATEX |
| Carte Espace Client | `savoir-faire/bandeau-tweed-*` | framatex.net `Design-sans-titre-15.jpg` | Idem |
| Carte Espace FRAMATEX | `savoir-faire/atelier-tissus-*` | framatex.net `Gilet-1.jpg` (atelier) | Idem |
| Bandeau de chiffres | `savoir-faire/bandeau-atelier-*` | framatex.net `Framtex-atelier-de-confection.jpg` | Idem |
| Section Équipe | `notre-solution-equipe.*` | framatex.net `banner-17.jpg` | Idem |
| Logo de l'en-tête | `brand/logo-framatex-plaque-{240,480}` | Recadrage horizontal, sans retouche, du logo officiel carré | Logo officiel |
| Icônes | `brand/icons/landing-sprite.svg` (16 symboles) | Phosphor Icons 2.1.1 | MIT |

- **Ancien portrait** (`hero-textile-woman.*`) : son origine n'est pas documentée. Il n'est plus
  affiché, mais les fichiers sont conservés pour permettre un retour arrière.
- **Façade** : framatex.net ne publie aucune photo de façade, et aucune n'a été fabriquée.

## 4. Mesures

**Protocole**

- Chromium headless, cache vide, HTTP/1.1 local.
- Même machine pour la version `a88428f` (avant) et la version finale (après).
- Parcours complet jusqu'en bas de page.
- CLS mesuré par PerformanceObserver (`layout-shift`, hors interactions).

| Landing | Avant (`a88428f`) | Après |
|---|---:|---:|
| 1440 px : images, parcours complet | 616 Ko (25 requêtes) | **430 Ko** (27) |
| 1440 px : total, parcours complet | 1 538 Ko | 1 378 Ko |
| 1440 px : premier affichage | 314 Ko | 314 Ko |
| 390 px : images, parcours complet | 597 Ko | **449 Ko** |
| 390 px : total, parcours complet | 831 Ko | 710 Ko |
| CLS au chargement (1440 / 390) | 0,009 / 0 | 0,0004 / 0 |
| CLS sur le parcours complet (1440 / 390) | 0,010 / 0,0006 | **0,005 / 0,003** |

- **Poids des images** : il baisse de 186 Ko sur ordinateur.
- **Chargement** : seul le hero est prioritaire (préchargement `imagesrcset`) ; les autres photos se
  chargent en différé.
- **Pas de nouvelle bibliothèque.**

## 5. Tests

Tous exécutés localement : PostgreSQL 16, bases de recette isolées, données fictives, aucun envoi
d'email et aucun appel externe.

### Version finale

| Suite | Résultat |
|---|---|
| `pytest tests` | **321 passed** |
| `tests/*.cjs` (23) et `node --check static/*.js` | OK |
| `validate_landing_interactive` (nouvelle, détail ci-dessous) | **21/21** |
| `validate_landing_motion` (adaptée au design validé) | 31/31 |
| `validate_landing_savoir_faire` · `validate_partnership_carousel` · `validate_cinematic_3d` (dossier 3D et tissu) | 66/66 · 7/7 · OK |

`validate_landing_interactive` vérifie :

- des clics réels sur les 4 accès (en-tête et cartes), jusqu'à l'ouverture des pages d'accès ;
- un défilement à la molette, en descente puis en remontée, avec suivi de la section active ;
- l'en-tête compact ;
- le focus clavier ;
- le menu mobile, ouvert au toucher et fermé par Échap ;
- l'absence de débordement horizontal ;
- le rétrécissement de la photo du hero au défilement, et son absence en mouvement réduit ;
- le mouvement réduit et le fonctionnement sans JavaScript.

`validate_landing_motion` a été adaptée : aucune inclinaison, parallaxe sur ordinateur seulement, cartes
levées sans perspective, boutons immobiles.

### Non-régression métier

Exécutée sur la même branche, juste avant l'ajustement final de l'en-tête et du hero, qui ne touche que
la landing :

| Recette | Résultat |
|---|---|
| `validate_internal_ui` | 7 parcours, 0 erreur JS |
| `validate_buttons_profiles_ui` | 135 actions |
| `validate_document_workspace` | 9/9 |
| `validate_costume_technician` | OK |
| `validate_document_purge_ui` | 9/9 |
| `validate_document_deletion_ui` | 5/5 |
| `validate_document_reliability_ui` | 20/20 |
| `validate_document_viewer_ui` | 8/8 |
| `validate_business_requirements_ui` | 6/6 |
| `validate_business_memory_ui` | 13/13 |
| `validate_client_workflow_ui` | Scénario complet |
| `validate_access_ui` | OK |
| `validate_sessions_ui` | 9/9 |
| `validate_email_ui` (sans envoi) | 11/11 |
| `validate_unified_assistant_ui` | 7/7 |
| `qa_platform_review` | 96/96 |
| `demo_full_platform` | 139/139 |

Aucun incident intermittent sur cette exécution.

### Preuves

**Défilement réel** (18 s) : `docs/landing-interactive-captures/defilement-1440.mp4`.

- Elle contient une image par pas de molette, en descente puis en remontée, assemblée par ffmpeg à
  6 images par seconde.
- La vidéo native de Playwright n'est pas disponible ici. C'est donc une succession d'états réels, pas
  une captation à 60 images par seconde.

**Captures avant/après** : `docs/landing-interactive-captures/compare-*.jpg` (hero à 1440 et à 390 px,
section des espaces, page complète).

## 6. Écarts aux maquettes

- **Logo** : le logo officiel remplace le logo approximatif des maquettes.
- **Photos** : photos officielles (costume, tissu tweed, atelier) au lieu de la personne, des
  échantillons et de la façade générés.
- **À votre demande** : boutons du hero et raccourcis retirés, bien qu'ils figurent dans la maquette 01.
- **En-tête** : enrichi au-delà de la maquette (icônes, mention « Portail documentaire », téléphone,
  pastilles d'accès).
- **Textes des cartes** : ceux du brief validé.
- **Section active du menu** : seules les sections présentes dans le menu sont soulignées. Entre deux
  ancres, la précédente reste active.

## 7. Intégration continue

Le workflow `tests.yml` ne se déclenchait que sur `main`, `integration/**`, `feat/**` et `fix/**` : la branche
`design/final-landing-interactive` n'était donc jamais testée par GitHub Actions. `design/**` a été ajouté aux
déclencheurs (aucune autre modification du workflow). Le run du commit de tête est indiqué dans le message de
livraison.

## 8. Limites

- **Logo ECC** : toujours non fourni.
- **Non exécutés** : Windows réel, Gemini, SMTP et Gmail réels.

## 9. Version

Contenu validé au commit `7b6fbe64210fa9299d27d85af22c0c5bd7b7d0a9` ; le commit suivant n'ajoute que cette section. SHA de tête :
`git ls-remote origin design/final-landing-interactive`.
