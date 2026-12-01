# Intelligence documentaire hybride

## Architecture livrée

Le chemin de décision est désormais explicite dans `analysis.pipeline` :

1. lecteur natif du format ;
2. OCR uniquement lorsqu’un scan ou une page sans texte l’exige ;
3. règles métier et extraction de champs avec source/page ;
4. seconde lecture ciblée en cas de limitation, ambiguïté ou confiance faible ;
5. validation humaine obligatoire.

Gemini reste facultatif et ne peut pas corriger directement une valeur. Les champs gardent la valeur originale, la valeur normalisée, l’extrait source, la confiance et le statut proposé/ambigu.

## Validation PaddleOCR

Un venv séparé `.venv-ocr` a été installé avec Python 3.12, `paddlepaddle 3.3.1` et `paddleocr 3.4.1`. Sur le fixture synthétique `hybrid-fixture.png`, PaddleOCR a reconnu exactement 16/16 tokens : client, quantité et montant. Initialisation : 7,782 s ; inférence CPU : 2,708 s ; RSS observée : 972 MiB.

Tesseract a reconnu les mêmes 16/16 tokens sur le même fixture : 0,982 s et 67 MiB. Cette mesure favorise donc Tesseract pour les petits documents propres ; Paddle reste utile pour les scans et orientations plus difficiles, mais son coût mémoire doit être isolé.

Le fallback existant a été conservé : une panne ou un délai Paddle relance Tesseract et marque explicitement l’avertissement, sans transformer l’extraction en validation.

## PP-StructureV3

`paddlex[ocr] 3.4.3` a été installé et `PP-StructureV3` s’initialise avec succès, mais l’inférence CPU du tableau échoue avec `ConvertPirAttribute2RuntimeAttribute` dans oneDNN/PaddlePaddle 3.3.1. Le pipeline est donc **expérimental bloqué**, non activé dans le worker. La preuve est `docs/evidence/final-release-candidate/pp-structure-benchmark.json`.

## Benchmark

Le script reproductible est `scripts/benchmark_hybrid_intelligence.py`. Ses résultats sont dans `docs/evidence/final-release-candidate/hybrid-benchmark.json`. Aucun corpus opérationnel ni donnée personnelle n’a été utilisé ; les métriques sont un smoke benchmark, pas une généralisation scientifique. CER/WER et précision/rappel nécessitent encore un corpus annoté externe.

## Décision

Déployer en recette : extraction native + Tesseract/PaddleOCR isolé. Ne pas activer PP-StructureV3 ni une vérification Gemini automatique avant correction du runtime CPU et évaluation indépendante.
