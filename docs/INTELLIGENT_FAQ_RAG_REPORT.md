# FAQ intelligente et architecture RAG

## Périmètre

La branche `feat/intelligent-faq-rag` part de `feat/mobile-qr-order-passport` (`7afd454`). Le chatbot métier reste séparé et continue d’interroger les données métier autorisées. Le libellé utilisateur « Assistant de navigation » a été remplacé par « FAQ intelligente » ; les routes historiques `/api/assistant/guide` restent compatibles pour les intégrations existantes.

La FAQ couvre les commandes et lancements, les quatre sous-dossiers, les documents et versions, la complétude, les validations, les alertes, les habilitations, les emails, l’OCR, la mémoire métier et le passeport QR.

## Architecture

1. `app/faq_knowledge.py` contient des passages courts, vérifiés et versionnables. Chaque entrée possède une catégorie, des mots-clés, une réponse, des étapes, une destination d’interface et une permission.
2. `GET /api/assistant/faq/catalog` renvoie uniquement les catégories et questions visibles pour l’utilisateur courant.
3. `POST /api/assistant/faq` normalise accents/casse, tolère les fautes raisonnables, classe les passages locaux et refuse les questions ambiguës ou hors périmètre lorsqu’il n’y a pas assez de preuve.
4. Les réponses locales citent `KB-<identifiant>`, donnent les étapes et un lien vers une rubrique existante. Aucune commande SQL ou destination générée n’est exécutée.
5. Le chatbot métier conserve son pipeline de récupération des commandes, documents, OCR, mémoire et communications puis son classement Gemini facultatif. Gemini ne reçoit donc que les passages déjà sélectionnés et autorisés ; la FAQ simple n’appelle pas Gemini.

Les contrôles serveur recalculent les habilitations pour chaque requête. Une question sur un sous-dossier non autorisé est traitée comme hors périmètre et ne révèle pas son contenu. La récupération du mot de passe administrateur n’est pas documentée.

## Mesures et tests

- Corpus de non-régression : 50 questions couvrant formulations indirectes, accents, fautes (`livrason`, `factur`), ambiguïtés et deux questions hors périmètre.
- Le corpus déterministe est exécuté par `tests/test_faq_rag.py` ; résultat local : 50/50 correspondances ou refus sûrs.
- Tests JavaScript locaux : `tests/test_design_019.cjs`, `tests/test_workspace_frontend.cjs`, syntaxe de `assistant.js`, `app.js` et `workspace.js` réussis.
- Les réponses FAQ locales retournent `retrieved_passages=1` et une estimation de tokens calculée sur le passage/réponse. Les requêtes simples n’engendrent aucun appel Gemini ; cette réduction est la référence avant/après pour la consommation externe.
- Les tests API d’habilitations ajoutés vérifient qu’un collaborateur Rose ne voit pas les entrées Administration ni la procédure Facture du dossier Vert, mais peut consulter la procédure Bon de livraison Rose.

La suite PostgreSQL complète et les tests d’intégration seront confirmés par GitHub Actions après publication. Aucune recette Gemini réelle n’est nécessaire pour la FAQ locale ; son activation reste conditionnelle aux variables et autorisations déjà présentes.

## Limites restantes

La base de connaissances est volontairement déclarative : une fonctionnalité nouvelle doit recevoir une entrée FAQ vérifiée. Les questions métier portant sur des valeurs de commandes restent du ressort du chatbot, pas de la FAQ. Les performances physiques et l’expérience sur téléphone doivent être mesurées dans la recette Windows habituelle.
