# Photographies « savoir-faire » — provenance et droits

Toutes les photographies proviennent de la page d'accueil officielle https://framatex.net/ (médias
WordPress `wp-content/uploads/…`, URL relevées dans le HTML le 1er décembre 2026). Réutilisation sur la
plateforme confirmée par FRAMATEX (accord transmis par le porteur du projet le 1er décembre 2026). Les fichiers
sont recompressés et servis localement : aucun lien direct vers framatex.net.

| Fichiers locaux | Source framatex.net | Original | Usage |
|---|---|---|---|
| `costumes-{400,720}` | `2023/09/Costume-1.jpg` | 1400×900 | Carte Costumes |
| `chemises-{400,720}` | `2023/09/Chemise.jpg` | 1400×900 | Carte Chemises |
| `manteaux-{400,720}` | `2023/09/Manteau.jpg` | 1400×900 | Carte Manteaux |
| `pantalons-{400,720}` | `2023/09/Pantalon.jpg` | 1400×900 | Carte Pantalons de ville |
| `vetements-professionnels-{400,720}` | `2023/09/vetement.jpg` | 1400×900 | Carte Vêtements professionnels |
| `gilets-{400,720}` | `2023/09/Gilet.jpg` | 1400×900 | Carte Gilets |
| `bermudas-{400,720}` | `2023/09/Bermuda.jpg` | 1400×900 | Carte Bermudas |
| `maillots-de-bain-{400,720}` | `2023/09/Maillot.jpg` | 1400×900 | Carte Maillots de bain |
| `bandeau-tweed-{960,1600}` | `2023/09/Design-sans-titre-15.jpg` | 1920×1380 | Fond « FRAMATEX en chiffres » (recadré 2:1, léger flou sous voile) |
| `atelier-tissus-{640,1100}` | `2023/09/Gilet-1.jpg` | 1400×900 | « Notre équipe et nos services » |
| `bandeau-atelier-{960,1600}` | `2023/03/Framtex-atelier-de-confection.jpg` | 1920×830 | Fond « FRAMATEX en chiffres » (depuis la refonte interactive) |
| `table-de-coupe-{640,1200}` | `2024/07/shutterstock_730137181-scaled.jpg` | 2560×1709 | « Notre solution » |

**Shutterstock** : `table-de-coupe` est une image Shutterstock (n° 730137181) publiée par FRAMATEX sur son
site. Son usage ici repose sur l'accord de FRAMATEX ; la preuve de licence (titulaire, type de licence)
doit être conservée par FRAMATEX. En cas de doute, remplacer par une photo d'atelier FRAMATEX.

Chaque image existe en AVIF, WebP et JPG ; le navigateur n'en télécharge qu'une (`<picture>`/`image-set()`),
uniquement à l'approche (`loading="lazy"`, fond chargé par IntersectionObserver).
Poids (AVIF / WebP / JPG) : cartes 400 px 2–9 / 3–15 / 8–19 Ko ; bandeau 960 px 23 / 73 / 82 Ko,
1600 px 60 / 176 / 220 Ko ; atelier 1100 px 39 / 57 / 108 Ko ; table de coupe 1200 px 34 / 48 / 100 Ko.

## Refonte interactive (options validées)

- Carte **Espace Client** : `bandeau-tweed-{960,1600}` (gros plan de tissu tweed, officiel).
- Carte **Espace FRAMATEX** : `atelier-tissus-{640,1100}` (atelier officiel). Aucune photo de façade n'existe
  sur framatex.net ; aucune façade avec enseigne n'a été fabriquée.
- Section **Équipe** : `../notre-solution-equipe.*` (`2022/08/banner-17.jpg`, l'image que framatex.net associe
  à « Une équipe dédiée »).
- **Hero** : `../hero-textile-woman.*` conservé (fourni et validé par l'équipe, voir `../README.md`) ; son origine
  photographique n'est pas documentée dans le dépôt.
- **Logo de l'en-tête** : `/assets/brand/logo-framatex-plaque-{240,480}` = recadrage horizontal, sans retouche,
  du logo officiel carré `logo-framatex.jpg` (bleu nuit, lettrage blanc et cyan), pour la barre blanche.
