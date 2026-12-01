# Agent de vérification documentaire contextuelle

Branche : `feat/contextual-document-verification-agent`
Base : `fix/final-performance-ocr-stability`.

## Audit de l'existant

- La lecture bornée existante extrait du texte natif, OCR Tesseract ou PaddleOCR
  dans un processus limité ; le worker retombe sur Tesseract si PaddleOCR échoue.
- Le classificateur déterministe existant s'appuie sur les en-têtes, le contenu
  et le nom de fichier. Le nom ne peut donc pas à lui seul imposer un type.
- Les rapprochements SHA-256, versions et doublons étaient déjà explicables et
  nécessitaient une décision humaine.
- Les contrôles de cohérence, checklist, mémoire métier et chatbot respectaient
  déjà les habilitations, mais aucune synthèse ne reliait tous ces indices au
  choix final de la case de dépôt.
- PP-StructureV3 reste volontairement hors du chemin critique : son inférence
  CPU n'est pas validée sur cette plateforme. Aucun contrôle nouveau ne dépend
  de lui.

## Capacités implémentées et validées

`app/contextual_verification.py` calcule localement, au dépôt et à la
publication, des constats avec preuves et recommandations :

- divergence entre le type/case choisi et le contenu reconnu ;
- références de commande, article ou lancement incompatibles ;
- client, fournisseur ou atelier écrit dans le document incompatible avec les
  partenaires déjà associés à la commande (le nom attendu n'est pas divulgué à
  un collaborateur restreint) ;
- informations habituellement attendues mais non repérées (constat prudent,
  jamais preuve que l'information est absente) ;
- quantité différente de la fiche commande lorsque les deux valeurs sont
  disponibles ;
- OCR/lecture incertains, tableaux non interprétés intégralement, doublons et
  versions rapprochées ;
- vigilances ouvertes de mémoire métier pour les partenaires mentionnés, mais
  uniquement quand la note est déjà visible avec les habilitations de l'utilisateur.

Le résultat est persisté avec `DocumentIdentification.analysis`, sur le dépôt
guidé **comme sur l'endpoint historique de dépôt direct**, affiché dans le
dialogue de dépôt et la fiche de lecture, journalisé, puis présenté au
dashboard/chatbot via les priorités seulement aux utilisateurs ayant
`document.read` et `controls.read` dans le bon sous-dossier. Une notification
idempotente est créée pour les constats matériels, avec les mêmes contrôles
d'accès à la création et à la lecture.

Le document est toujours conservé dans la case humaine choisie. L'agent ne
déplace, ne supprime, ne fusionne ni ne valide automatiquement une pièce ou une
valeur. L'abstention est explicite lorsque les indices sont insuffisants.

## Gemini et classificateur V3

Les voies locales déterministes restent prioritaires. Le plan d'analyse existant
indique uniquement `gemini_eligible` en cas d'ambiguïté/limitation ; aucun
document n'est transmis à Gemini par cette livraison. Le Gemini actuel est
textuel, destiné au chatbot, et aucun secret ni consentement de transmission
documentaire n'était disponible pour une validation multimodale réelle.

La capacité Gemini multimodale est donc **préparée mais non implémentée/non
validée** : elle devra exiger une configuration explicite, une autorisation de
transmission, une minimisation du contenu envoyé, une réponse structurée avec
citations et une confirmation humaine. Le classificateur V3 de Rudolf est
considéré expérimental ; il n'est pas promu ni utilisé pour automatiser une
décision documentaire.

## Tests réellement exécutés

- `tests/test_intake.py` : 22 réussis, dont dépôt mal nommé/classé en facture
  alors que le contenu est un bon de livraison d'une autre commande, et dépôt
  correctement classé malgré un nom de fichier non significatif. Le scénario
  erroné couvre aussi une divergence de client ; un document à deux natures
  contradictoires aboutit explicitement à une abstention. Le dépôt
  direct historique vérifie également que l'enveloppe contextuelle est créée.
- `tests/test_internal_operations.py` : régression dashboard/habilitations
  incluse (51 tests ciblés au total avec intake).
- Suite Python complète avant l'extension multimodale : 315 réussis
  (avertissements tiers AnyIO/Starlette préexistants uniquement). La suite
  finale de la branche multimodale passe à 316 réussis ; voir le rapport dédié.
- Recette Chromium `validate_document_reliability_ui.py` : 20 contrôles
  réussis à 1440 px et 390 px, incluant un vrai dépôt du faux
  `facture-trompeuse.pdf`, ouverture de la fiche de lecture et vérification des
  preuves de type/référence. Capture :
  `docs/evidence/contextual-document-verification/reliability/00-controle-contextuel.png`.
- Vérifications syntaxiques Python et JavaScript réussies.

Les nouveaux scénarios prouvent la détection, les indices, la persistance et
l'absence de reclassement automatique. Les métriques de précision globale,
fausses alertes et performance sur un corpus industriel annoté restent **non
mesurées** : aucun jeu de vérité terrain autorisé n'a été fourni. Elles ne sont
donc pas revendiquées comme validées.

## Limites déclarées

- Les tableaux Word/Excel sont repérés mais pas reconstruits avec PP-Structure.
  Les lignes/colonnes et totaux restent à confirmer dans la source.
- Une valeur absente de l'extraction est une recommandation de vérification,
  jamais une non-conformité automatique.
- Les alertes de mémoire et les priorités ne révèlent aucune note provenant
  d'une commande ou d'un sous-dossier non autorisé.
