# Icônes FRAMATEX — provenance et licences

Seuls les SVG réellement utilisés sont copiés ici ; aucun CDN, aucune bibliothèque complète.

| Fichier / usage | Source | Révision | Licence |
|---|---|---|---|
| Table `ICON` de `static/app.js` (navigation, actions : tableau de bord, dossiers, notifications, chatbot, assistant, messagerie, imports, administration, journal, ajout, recherche, etc.) | Phosphor Icons, style Regular — `@phosphor-icons/core` `assets/regular/*.svg` | 2.1.1 (npm) | MIT — `LICENSE-Phosphor.txt` |
| `dossier-jaune.svg`, `dossier-rose.svg`, `dossier-bleu.svg`, `dossier-vert.svg` | Phosphor `folder-open-duotone.svg`, tracé inchangé, seule la couleur de remplissage est fixée (code métier des sous-dossiers) | 2.1.1 | MIT |
| `file-pdf.svg`, `file-word.svg`, `file-table.svg` | Material Icon Theme `icons/pdf.svg`, `word.svg`, `table.svg` | 5.23.0 (npm `material-icon-theme`) | MIT — `LICENSE-Material-Icon-Theme.txt` |

`file-table.svg` est un pictogramme générique de tableur, pas le logo officiel Microsoft Excel ;
`file-word.svg` est le pictogramme de format du thème Material, pas une marque déposée reproduite.
Les tracés ne sont pas modifiés. Pour mettre à jour : `npm pack @phosphor-icons/core@<version>` puis
recopier les fichiers concernés (le générateur est décrit dans `docs/DESIGN_PROGRESS.md`).
