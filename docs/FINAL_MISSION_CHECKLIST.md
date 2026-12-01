# Checklist de la release candidate

- [x] Branche de release candidate créée sans modifier `main`.
- [x] Références Bilal/Rudolf vérifiées.
- [x] Rapports historiques relus.
- [x] Installer PaddleOCR dans un environnement séparé ; wheels Python 3.12 disponibles.
- [x] Mesurer extraction Tesseract/Paddle sur un fixture isolé ; benchmark versionné.
- [x] Vérifier le fallback et documenter la reprise du worker OCR.
- [x] Auditer la synchronisation de fiche et tester une révision obsolète.
- [ ] Rejouer PP-StructureV3 après correction de la compatibilité oneDNN.
- [ ] Rejouer les charges 10/25/50/100 avec le même scénario.
- [ ] Rejouer tests Python, JavaScript, Chromium, migrations et sécurité.
- [ ] Mettre à jour la matrice de readiness et le plan de recette Windows.
- [ ] Committer chaque lot puis pousser `integration/final-framatex-release-candidate`.

## Règle de preuve

Une importation réussie n’est pas une validation OCR. Une réponse HTTP n’est pas une validation métier. Une acceptation SMTP ne prouve pas la réception. Les rubriques non exécutées restent `Non testé`.
