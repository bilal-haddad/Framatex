# FRAMATEX — Refonte graphique : rapport final

- **Branche** : `feat/landing-savoir-faire`, créée depuis `feat/final-multimodal-document-intelligence`
  (`7f92e4ea2b8ebfdaa49862f114d0a9aaf5984a5a`). `main` n'est pas modifiée.
- **Périmètre** : présentation et ergonomie uniquement.
  - Inchangés : backend, routes, droits, données, secrets, OCR, Gemini, chatbot, mémoire métier,
    messagerie/outbox, synchronisation, tableau de bord mensuel.
- **Suivi détaillé** des lots, décisions et fichiers : `docs/DESIGN_PROGRESS.md`.

## 1. Ressources et licences

| Ressource | Provenance | Licence / droits | Fichiers |
|---|---|---|---|
| Logo FRAMATEX horizontal | framatex.net, `wp-content/uploads/2023/03/framatex-02.png` (PNG transparent 1667×834) | Logo officiel FRAMATEX | `static/brand/logo-framatex-blanc-{480,960}.{png,webp}` (rogné, 17 à 65 Ko) |
| Logo FRAMATEX carré | Déjà présent (`static/landing/logo-framatex.jpg`) | Logo officiel fourni par l'équipe | Favicons `static/brand/favicon-32.png`, `apple-touch-icon.png` |
| 11 photographies | framatex.net (Costume-1, Chemise, Manteau, Pantalon, vetement, Gilet, Bermuda, Maillot, Design-sans-titre-15, Gilet-1, shutterstock_730137181) | Réutilisation confirmée par FRAMATEX. Pour l'image Shutterstock, FRAMATEX doit conserver la preuve de licence | `static/landing/savoir-faire/` : inventaire, dimensions et poids dans `SOURCES.md` |
| Polices | Open Sans (déjà présente) ; Source Serif 4 (`@fontsource-variable/source-serif-4` 5.2.8) | SIL OFL 1.1 | `static/brand/fonts/` + `OFL-*.txt` |
| Icônes d'interface | Phosphor Icons `@phosphor-icons/core` 2.1.1, styles Regular et Duotone | MIT | Tables `ICON` / `FX_LUCIDE` (en JS) et `static/brand/icons/dossier-*.svg` |
| Pictogrammes de format | Material Icon Theme `material-icon-theme` 5.23.0 (pdf, word, table) | MIT. `table.svg` n'est pas le logo Excel | `static/brand/icons/file-*.svg`, `NOTICE.md` |
| Logo ECC | — | **Bloqué** : aucun fichier institutionnel fourni | Le partenariat reste nommé en texte |

Les ressources externes ont été téléchargées une seule fois, puis servies localement. Il n'y a ni CDN ni
lien direct vers framatex.net en production.

## 2. Écrans réellement modifiés

**Landing (`/`)**

- Logo officiel dans l'en-tête et le pied de page.
- Titres en Source Serif 4 : l'ancienne pile serif système retombait sur Times New Roman sous Windows.
- « Notre solution » : photo de la table de coupe.
- Bandeau défilant de la gamme.
- Trois nouvelles sections :
  - **Notre savoir-faire** : 8 cartes. Le menu « Savoir-faire » y mène désormais, et la chaîne de
    valeur passe sur `#chaine-de-valeur`.
  - **FRAMATEX en chiffres** : 35 ans, 7 ateliers, 27 collaborateurs, 1 500 produits finis par jour.
  - **Notre équipe et nos services** : accordéon des 6 services.
- Hero, Dossier Jaune 3D, choix des espaces, chaîne de valeur, partenariat, appel à l'action et pied
  de page : conservés.

**Effets.** Ils reprennent le comportement observé sur framatex.net, réécrit en CSS et JavaScript natifs :

| Effet | Mise en œuvre |
|---|---|
| Apparition au défilement | Système `.reveal` existant |
| Chevron des boutons | 0,4 s, courbe `cubic-bezier(.21,.6,.35,1)` relevée dans le CSS du site officiel |
| Compteurs | Joués une seule fois, avec espace fine insécable (« 1 500 ») |
| Bandeau | Défilement continu, en pause au survol |
| Parallaxe | Fond fixe, seulement à partir de 1100 px avec un pointeur fin |
| Accordéon | Élément `<details>` natif, utilisable au clavier |

- **Mouvement réduit** : valeurs finales affichées directement, bandeau arrêté, ni parallaxe ni zoom.
- Les durées d'apparition du site officiel ne sont pas exposées dans son code (valeurs par défaut du
  thème). Nous gardons nos durées ; je ne revendique pas de reproduction exacte.

**Espace FRAMATEX**

- Logo officiel dans le menu latéral et sur les pages de connexion.
- Photo officielle d'atelier sur la page de connexion.
- Icônes Phosphor partout, y compris l'ancien jeu Lucide de la connexion et des sessions.
- Libellés « Tableau de bord » et « Assistant de navigation », ce dernier distinct du « Chatbot
  métier ».
- Dossier Jaune :
  - dossiers ouverts colorés jaune, rose, bleu et vert ;
  - pictogrammes PDF, Word et tableur devant chaque document ;
  - chiffres tabulaires.

**Espace Client**

- Icônes Phosphor.
- Photo officielle de la table de coupe et logo officiel sur le visuel de connexion.
- Logo carré conservé sur les en-têtes clairs : le logo officiel blanc y serait illisible.

**Charte commune (`static/brand/tokens.css`)**

- Deux familles de polices seulement : Open Sans et Source Serif 4. DM Sans et Manrope sont retirées.
- Bleu `#003B70` et cyan `#2DAAE1`, alignés sur framatex.net.
- Codes jaune, rose, bleu et vert des sous-dossiers inchangés.

**Non modifiés volontairement**

- Écrans d'analyse documentaire, consentements de seconde lecture, réglages de messagerie et actions
  sensibles : ils bénéficient seulement de la charte.
- Les avertissements (données de démonstration, mode test, confirmations) sont conservés.

## 3. Mesures

**Protocole**

- Chromium headless (Playwright), cache vide à chaque mesure (nouveau contexte).
- HTTP/1.1 sur 127.0.0.1, même machine et même jeu de données de démonstration pour les deux versions.
- Parcours complet : chargement, défilement jusqu'en bas par pas de 400 px, attente de 1,2 s.
- Poids = somme des `encodedDataLength` (CDP).

| Landing | Avant (`7f92e4e`) | Après | Écart |
|---|---:|---:|---:|
| 1440 px : premier affichage | 259 Ko | 314 Ko | +55 Ko (police serif, logo) |
| 1440 px : images, parcours complet | 489 Ko (14 requêtes) | 616 Ko (25) | **+127 Ko** |
| 1440 px : total, parcours complet | 1 337 Ko | 1 538 Ko | +201 Ko |
| 390 px : images, parcours complet | 530 Ko | 597 Ko | **+67 Ko** |
| 390 px : total, parcours complet | 691 Ko | 831 Ko | +140 Ko |
| Événement `load`, 1440 px (local) | 132 ms | 229 ms | Mesure locale indicative, bruitée |

- La cible était moins de 700 Ko d'images supplémentaires : l'ajout mesuré est de **+127 Ko** sur
  ordinateur et de +67 Ko sur mobile.
- Une seule variante est téléchargée par image : AVIF sous Chromium.
- Les photos des cartes ne sont pas chargées au premier affichage ; la recette dédiée le vérifie.
- Aucune vidéo n'a été ajoutée.

## 4. Tests et résultats

Exécutés localement sur PostgreSQL 16, avec des bases de recette isolées et des données fictives.

| Suite | Résultat |
|---|---|
| Python `pytest tests` (`FRAMATEX_DB_SCHEMA=framatex_tests`) | **317 passed** (316 sur la base, +1 test landing) |
| JavaScript `tests/*.cjs` + `node --check static/*.js` | 23/23, aucune erreur de syntaxe |
| `validate_landing_savoir_faire` (nouvelle, 1440/1024/768/390, mouvement réduit) | 66/66 |
| `validate_landing_motion` · `validate_partnership_carousel` · `validate_cinematic_3d` | 31/31 · 7/7 · OK |
| `validate_internal_ui` | 7 parcours, 52 captures, 0 erreur JS |
| `validate_buttons_profiles_ui` (admin, technicien responsable, technicien de dépôt, client) | 135 actions, 0 erreur JS |
| `validate_document_workspace` · `validate_costume_technician` · `validate_document_purge_ui` | 9/9 · OK · 9/9 |
| `validate_document_reliability_ui` · `validate_document_viewer_ui` · `validate_business_requirements_ui` | 20/20 · 8/8 · 6/6 |
| `validate_business_memory_ui` · `validate_client_workflow_ui` · `validate_access_ui` · `validate_sessions_ui` | 13/13 · scénario complet · OK · 9/9 |
| `validate_email_ui` (sans envoi réel) · `validate_unified_assistant_ui` | 11/11 · 7/7 |
| `qa_platform_review` · `demo_full_platform` | 96/96 · 139/139 |
| `validate_document_deletion_ui` | Voir l'incident ci-dessous |

**Échecs intermittents observés**

Deux échecs se sont produits chacun une fois : `validate_buttons_profiles_ui` (lot 3) et
`validate_document_deletion_ui` (lot 5).

- **Cause** : dans les deux cas, une fenêtre de document encore ouverte (`#overlay-root`) intercepte
  le clic suivant. Ce point est établi par la capture et la trace Playwright.
- **Relances** :
  - `validate_buttons_profiles_ui` : relancée et réussie, 135/135.
  - `validate_document_deletion_ui` : réussie 2 fois sur 2 sur cette branche et 2 fois sur 2 sur la
    base `7f92e4e`.
- **Conclusion** : l'enchaînement des recettes est préexistant. Ni la mise en page des fenêtres ni
  leur fermeture n'ont été modifiées.
- **Suite possible** : attendre explicitement la fermeture de la fenêtre dans ces deux recettes.

**GitHub Actions** (`tests.yml`) : succès sur les commits poussés.

| Commit | Run |
|---|---|
| `421157e` | https://github.com/bilal-haddad/Framatex/actions/runs/46595020935 |
| `0fc4a3c` | https://github.com/bilal-haddad/Framatex/actions/runs/46596731610 |
| `ac93873` | https://github.com/bilal-haddad/Framatex/actions/runs/46598075456 |

Le run du commit final est indiqué au § 7.

## 5. Captures

`docs/design-captures/` :

- **Comparaisons avant/après** (`compare-*.jpg`) :
  - landing en 1440 px et en 390 px ;
  - connexion, Dossier Jaune et tableau de bord en 1440 px ;
  - tableau de bord en 390 px.
- **Vues des nouvelles sections** (`landing-*.jpg`), dont la vue à 390 px en mouvement réduit.
- La recette `validate_landing_savoir_faire` produit en plus des captures à 1024 et 768 px.

## 6. Limites et prochaines étapes

- **Logo ECC** : aucun fichier institutionnel n'a été fourni ; il est à obtenir auprès de l'école.
- **Visuels « Choisissez votre espace » et hero** (`static/landing/redesign/`,
  `hero-textile-woman.*`) : conservés comme demandé. Leur provenance n'est pas documentée dans le dépôt
  et elle est à confirmer. Ils ne sont plus utilisés sur les pages de connexion.
- **Shutterstock** : l'image de la table de coupe est utilisée sur la base de l'accord de FRAMATEX.
  FRAMATEX doit conserver la preuve de licence ; sinon, il faut la remplacer par une photo d'atelier
  FRAMATEX.
- **Logo officiel blanc uniquement** : il n'existe pas de version pour fond clair. Les en-têtes clairs
  de l'espace Client gardent donc le logo carré. Une déclinaison sombre officielle permettrait d'unifier.
- **Profondeur de la refonte interne** : elle reste une harmonisation (charte, icônes, logo, libellés,
  Dossier Jaune), sans refonte écran par écran de l'analyse documentaire, de la messagerie ou des
  formulaires.
- **Non exécutés ici** : Windows réel, Gemini, SMTP ou Outlook réels. Les tests utilisent des services
  simulés et des données fictives.

## 7. Décisions en attente (retour du porteur du projet)

Après revue de la landing, trois zones restent à décider ; **rien n'est intégré tant que le porteur n'a pas
choisi** :

- **En-tête** : deux niveaux comme framatex.net (A1) ou version minimale (A2).
- **Hero** : courbe bleu nuit et titre animé (B1), bandeau d'accès à cheval (B2) ou parallaxe (B3).
- **« Choisissez votre espace »** : l'inclinaison 3D au survol penche aussi le texte. Trois options :
  - C1 : deux portes côte à côte, sans inclinaison ;
  - C2 : une bascule « client / collaborateur » avec captures réelles ;
  - C3 : la disposition actuelle, sans inclinaison.

Recommandation : A1 + B1 + C1.

## 8. Version

Contenu validé au commit `d5ee235e552a96fe991ce1f961f80bff43c07c3c`. Le commit suivant n'ajoute que cette section. Le SHA de tête
se vérifie avec `git ls-remote origin feat/landing-savoir-faire`, et son run GitHub Actions est listé
dans la page Actions de la branche.
