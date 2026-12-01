# FRAMATEX — Landing interactive : progression

- **Base** : `feat/gmail-api-oauth` @ `a88428fa8f70821f1e9e11cd6c5e60280a7c34eb` (contient
  `feat/advanced-conversational-business-intelligence` e23dc278 et `feat/landing-savoir-faire` b62ab5b ;
  CI Gmail : succès, runs 46611231907 et 46611209304). Aucun conflit : branche linéaire.
- **Branche** : `design/final-landing-interactive`. `main`, secrets et `.env` non touchés.
- **Options validées** : A1 (en-tête deux niveaux) + B1 (hero bleu nuit à courbe) + B3 (parallaxe) ;
  espaces « option 1 » (deux cartes visuelles). Maquettes = références de composition, non intégrées.

## Lots

- [x] 1. En-tête et hero
- [x] 2. Cartes des deux espaces et transitions entre sections
- [x] 3. Recette, corrections, rapport `docs/FINAL_LANDING_INTERACTIVE_REPORT.md`
- [x] 4. Ajustements après revue : boutons et raccourcis du hero retirés, photo costume (framatex.net) à la place du
  portrait, en-tête enrichi (icônes, mention « Portail documentaire », téléphone, pastilles d'accès)

## Décisions

- **En-tête** : barre bleu nuit (Villeneuve-d'Ascq · Casablanca, contact@framatex.net — adresses du pied de
  page de framatex.net) ; barre blanche avec le logo officiel (recadrage horizontal du logo carré), 4 liens en
  casse normale, accès « Espace Client » (contour) et « Espace FRAMATEX » (plein) vers `/espace-client` et
  `/espace-framatex` (parcours existants). Compact au défilement (barre supérieure repliée, hauteur et ombre),
  soulignement cyan animé, section active (`aria-current="location"`), menu mobile existant conservé.
- **Hero** : panneau bleu nuit, courbe SVG et liseré cyan dessiné au chargement, photographie d'origine à droite
  (aucun texte sur le visage). Titres « Vos commandes. Vos documents. Un seul espace. » révélés ligne par ligne,
  zoom lent unique de la photo, parallaxe au défilement sur ordinateur (pointeur fin) seulement ; plus
  d'inclinaison au pointeur ni de trame décorative. Sans JS : tout est visible (animations conditionnées à
  `body.is-ready`). Raccourcis vers les deux espaces à cheval sur le bas du hero.
- **Espaces** : deux cartes côte à côte (empilées < 900 px), photo officielle sous voile bleu nuit, icônes Phosphor
  (briefcase, building-office, check-circle, lock-simple) depuis `static/brand/icons/landing-sprite.svg`, bouton
  toujours visible. Survol/focus : zoom de l'image, voile allégé, translation de 4 px, chevron ; texte immobile.
  Révélation successive avec masque de l'image.
- **Transitions entre sections** : titres révélés par masque après le sur-titre, filet du sur-titre dessiné,
  image d'équipe révélée par masque latéral puis texte décalé, cartes savoir-faire en cascade (70 ms), chiffres
  en cascade avec compteurs une fois, teinte de fond qui s'installe (savoir-faire, espaces). Jamais de blocage
  du défilement, aucune boucle ajoutée ; `prefers-reduced-motion` neutralise tout.
- **Photos** : voir `static/landing/savoir-faire/SOURCES.md` (section « Refonte interactive »).

## Reprise

```
git fetch origin && git checkout design/final-landing-interactive
DATABASE_URL=postgresql+psycopg://…/base_dediee PYTHONPATH=. FRAMATEX_DB_SCHEMA=framatex_tests python -m pytest -q tests
for f in tests/*.cjs; do node "$f"; done
FRAMATEX_RECETTE_DATABASE_URL=postgresql+psycopg://…/framatex python scripts/validate_landing_motion.py
```

- [x] 5. Effets « l'image rétrécit » au défilement : hero en carte (ordinateur), images des sections (zoom arrière dans leur cadre)
