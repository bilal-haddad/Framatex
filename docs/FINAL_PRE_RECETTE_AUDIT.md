# Audit de pré-recette

## P0 — bloquant avant démarrage

| Sujet | État | Action |
|---|---|---|
| Perte silencieuse d’une fiche commande | Corrigé | révision ISO, verrou de ligne, 409, test de non-régression |
| OCR Paddle utilisé sans fallback | Corrigé/conservé | relance Tesseract et limitation explicite |
| PP-StructureV3 CPU | Bloqué expérimental | ne pas activer ; corriger la compatibilité Paddle/oneDNN |
| Données réelles pendant recette | Conforme | fixtures et bases jetables uniquement |

## P1 — avant pilote limité

- recette Windows native et restauration base + stockage ;
- test réel multi-navigateurs avec deux collaborateurs sur une commande ;
- analyse des 5xx sous saturation et réduction des requêtes dashboard ;
- corpus OCR annoté indépendant, incluant tableaux et mauvais scans ;
- décision DPIA avant activation Gemini.

## P2 — après pilote

- SSE uniquement si le polling est insuffisant ;
- PP-StructureV3 après correctif de runtime ;
- évaluation externe du classificateur V3 ;
- optimisation des agrégations historiques.

## Verdict pré-recette

**GO conditionnel** pour démarrer la recette fonctionnelle sur fixtures isolées. **NO-GO production** tant que Windows natif, la charge cible et le pipeline PP-Structure ne sont pas validés.
