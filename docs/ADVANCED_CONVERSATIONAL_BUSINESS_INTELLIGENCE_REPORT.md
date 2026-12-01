# Assistant conversationnel et intelligence métier avancée

Branche : `feat/advanced-conversational-business-intelligence`

## Livraison

La branche de référence `feat/landing-savoir-faire` a été récupérée depuis le
dernier commit distant `b62ab5b3639172455315f1c2eec0a666f9247db9`. Le chatbot
existant conserve ses plans typés, son retrieval PostgreSQL/OCR, ses citations,
sa mémoire conversationnelle signée et son filtrage par habilitations.

L'assistant de navigation accepte désormais une question libre lorsque les
règles locales ne reconnaissent pas la formulation. Gemini ne choisit qu'une
des rubriques réellement déclarées par FRAMATEX ; la réponse et les droits
restent contrôlés par le serveur. En cas d'absence de clé, de quota ou d'erreur,
le guide local répond explicitement en mode secours.

## Sécurité

- Aucun SQL généré par Gemini n'est exécuté.
- Les comptages, filtres, agrégations et recherches sont calculés par le
  backend et les citations proviennent des sources visibles.
- Le jeton de conversation est signé, limité à l'utilisateur et à la session.
- Les documents et notes métier restent soumis aux permissions existantes.
- L'état est consultable avec `GET /api/assistant/status` : `gemini`,
  `fallback_local` ou `active` sont indiqués sans exposer de secret.

## Configuration Windows

Dans le `.env` local uniquement, définir `GEMINI_API_KEY` et
`FRAMATEX_ASSIST_GEMINI_ENABLED=1`. Le modèle est choisi par
`FRAMATEX_GEMINI_MODEL`. Sans ces valeurs, l'application reste fonctionnelle
avec l'analyse locale. Aucun secret n'est versionné.

## Validation

Les tests de chatbot existants couvrent les relances, listes, comparaisons,
comptages, documents OCR, mémoire métier, emails, permissions et pannes Gemini.
Les appels Gemini réels restent conditionnés à une clé autorisée ; les tests
CI utilisent un fournisseur HTTP simulé et distinguent explicitement le mode
local du mode Gemini.
