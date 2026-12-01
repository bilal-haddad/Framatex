# Décisions techniques de la release candidate

## Décisions initiales

1. PostgreSQL reste la source de vérité. Les files OCR et email sont persistantes et idempotentes.
2. PaddleOCR est isolé du venv web Python 3.12 lorsque ses wheels l’exigent ; Tesseract reste le fallback explicite.
3. L’extraction native est prioritaire. OCR, analyse de structure et vérification IA sont déclenchés seulement lorsque la confiance ou le type de document le justifie.
4. Gemini ne peut proposer qu’une structure validée par le serveur. Il ne reçoit aucune donnée confidentielle sans activation autorisée et ne peut pas exécuter d’action sensible.
5. La synchronisation privilégie un polling groupé léger sur les endpoints existants, sauf preuve que SSE apporte un bénéfice supérieur à son coût d’exploitation Windows.
6. Les conflits concurrents doivent être détectables et traçables ; aucune écriture silencieuse ne doit écraser une version plus récente.
7. Le scénario de charge reste identique entre baseline et après optimisation. Aucune mesure ne sera améliorée artificiellement par réduction du parcours.

Ces décisions pourront être révisées uniquement avec une preuve de test et une note dans le rapport de progression.

## Décision après benchmark

PaddleOCR reste disponible dans un worker isolé, mais Tesseract demeure le choix par défaut pour les documents propres : il est quatre fois moins coûteux en mémoire sur le fixture et plus rapide. PP-StructureV3 est conservé comme dépendance optionnelle de laboratoire jusqu’à résolution de l’erreur CPU/oneDNN.
