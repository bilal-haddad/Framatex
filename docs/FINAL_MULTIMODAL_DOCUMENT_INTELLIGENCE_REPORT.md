# Intégration finale Gemini multimodal

Branche : `feat/final-multimodal-document-intelligence`  
Base : `feat/contextual-document-verification-agent` (`3837704`)

## Implémenté

- Schéma Pydantic `DocumentGeminiReview` et `DocumentGeminiFinding` pour les
  types proposés, case attendue, valeurs, anomalies, preuves, emplacements,
  recommandations, confiance et abstention.
- Appel Gemini multimodal réel via `google-genai` avec texte local borné et
  pièce jointe PDF/image/Word/Excel transmise comme partie binaire. Les lecteurs
  locaux (PDF, openpyxl, Word, PaddleOCR/Tesseract) restent prioritaires.
- Endpoint manuel `POST /api/document-versions/{id}/intake/gemini` protégé par
  habilitations `document.read` + `controls.read` et une confirmation explicite
  `allow_transmission=true`.
- Fusion persistée dans `DocumentIdentification.analysis`, avec avis Gemini
  séparé et findings préfixés `gemini_`. Aucun avis ne devient une preuve et
  aucune action sensible n'est exécutée automatiquement.
- Bouton de seconde lecture dans la fiche documentaire lorsqu'une configuration
  serveur compatible est disponible.

## Sécurité et coûts

Le chatbot et l'analyse documentaire disposent de variables d'activation
distinctes. La transmission exige deux opt-in, une session habilitée et une
confirmation humaine. Le contexte envoyé est limité aux références, champs,
coordonnées de source et extrait borné ; le fichier est limité à 6 MiB. Les
instructions présentes dans le document sont traitées comme données. Le
sémaphore et le timeout du client bornent les appels ; une erreur fournisseur
laisse les contrôles locaux intacts.

## Capacités et statut de validation

| Capacité | Statut |
| --- | --- |
| Extraction native/OCR locale | Implémentée et régressée |
| Seconde lecture multimodale Gemini | Implémentée, appel réel conditionné à une clé et autorisation |
| Fournisseur simulé | Testé par monkeypatch de l'appel de service et du schéma |
| Persistance après indexation | Testée |
| Déplacement/reclassement/validation automatique | Non autorisé par conception |
| Appel Gemini réel avec une clé de production | Non exécuté : aucune clé autorisée disponible dans l'environnement |
| PP-StructureV3 | Non requis |

## Tests

- `tests/test_intake.py` : scénario de consentement explicite, appel simulé,
  persistance et affichage de l'avis multimodal.
- Tests chatbot/Gemini existants conservés.
- Syntaxes Python/JavaScript vérifiées.

Avant un test réel, configurer uniquement dans l'environnement local :

```text
FRAMATEX_DOCUMENT_GEMINI_ENABLED=1
FRAMATEX_DOCUMENT_GEMINI_ALLOW_TRANSMISSION=1
GEMINI_API_KEY=<clé autorisée>
```

Utiliser exclusivement un document fictif ou explicitement autorisé, cliquer
sur « Demander une seconde lecture multimodale », puis contrôler les citations
et les valeurs sur l'original. Ne jamais considérer l'acceptation HTTP Gemini
comme une validation documentaire.
