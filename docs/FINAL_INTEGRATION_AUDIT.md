# Audit d’intégration finale FRAMATEX

## Références vérifiées

- Base Bilal : `bilal-haddad/Framatex`, `feat/email-messaging-automation`, commit `f6ca75a90127cf2beee7226282693b98691b9084`.
- Base Rudolf : `Rudolf-Staline/Framatex`, `main`, commit `071bde2f181a1e250ab776dd6eb55f284e2a2e7c`.
- Ancêtre commun : `2d1d74575658b4e7f25c8acc6cfbe412c82870d5`.
- Vérification distante du 30 novembre 2026 : les deux branches pointent encore sur les SHA annoncés.
- Divergence depuis l’ancêtre : 3 commits côté Bilal, 39 commits côté Rudolf, 98 fichiers ajoutés ou modifiés par Rudolf par rapport à la tête Bilal.

La branche de consolidation est créée depuis la tête Bilal : `integration/final-unified-framatex`. Aucun `main` n’est modifié.

## Matrice fonctionnelle avant intégration

| Domaine | Bilal | Rudolf | Décision de consolidation |
|---|---|---|---|
| Socle dossier jaune, Client, commandes, quatre sous-dossiers, validations, versions, OCR Tesseract, recherche, QR, matières, ORLI | Présent et couvert par la recette globale | Même ancêtre fonctionnel, avec adaptations stockage/indexation | Conserver le socle Bilal validé et intégrer les extensions sans retirer les routes existantes |
| Mémoire métier | Reconnaissance proactive, alias, fautes raisonnables, partenaires multiples, mentions, permissions par dossier | Validation humaine et alertes préventives, mais version de routes antérieure qui retire plusieurs capacités proactives | Conserver l’API proactive Bilal ; ajouter uniquement validation et alertes préventives compatibles |
| Messagerie | Outbox PostgreSQL, SMTP, worker, modèles, quotas, idempotence, brouillons, pièces jointes, automatisations | Absente de la tête Rudolf | Conserver intégralement Bilal et l’exposer au chatbot en lecture autorisée |
| Chatbot métier | Guide déterministe uniquement | Chat métier structuré, contexte signé, citations, plans de requêtes validés, Gemini facultatif | Intégrer Rudolf ; maintenir la séparation guide/chat et le repli local |
| Gemini | Absent | Interprétation/rang bornés, aucun SQL généré exécuté, désactivé sans clé | Intégrer désactivé par défaut ; aucun appel réel sans clé et autorisation |
| Index documentaire | Index plein texte PostgreSQL par version | File durable, passages avec page/feuille, worker séparé, reprise, embeddings privés facultatifs | Intégrer la file et les passages ; garder la recherche plein texte et la protection NUL Bilal |
| OCR | Tesseract borné dans le flux courant | PaddleOCR dans un worker séparé, repli Tesseract et provenance | Intégrer comme dépendance/worker facultatif séparé ; ne pas imposer Paddle à l’environnement web |
| Classification V2/V3 | Règles de production existantes | Scripts, corpus et rapports expérimentaux | Conserver les règles en production ; intégrer les expériences au laboratoire uniquement |
| Stockage | Fichiers privés locaux Windows | Backend local ou Supabase privé | Garder local par défaut ; intégrer Supabase comme option explicite, sans déplacer ni réimporter les fichiers locaux |
| PostgreSQL | Base PostgreSQL locale existante, pool borné, migrations 0019→0023 | Schéma privé forcé pour preview/Supabase, migrations divergentes 0022/0023 | Ne pas forcer un nouveau schéma sur Windows ; construire une migration de convergence idempotente |
| Premier démarrage | Administrateur existant/installation documentée | Setup initial opt-in fermé par défaut | Intégrer le setup fermé par défaut sans modifier les comptes existants |
| Windows | Superviseur web + worker email | Web uniquement ; OCR documenté comme service externe | Étendre le superviseur avec worker d’indexation facultatif et environnement OCR distinct |
| Linux/Vercel | Linux testé ; Vercel non destiné aux workers | Préparation Vercel/Supabase, stockage objet | Conserver le web stateless compatible ; documenter email/OCR hors Vercel |
| Interface | Design premium, animations, mémoire proactive et messagerie | Chatbot, citations, alertes préventives | Fusion additive, sans refonte esthétique ni doublon de navigation |

## Conflits explicites et silencieux

### Graphe Alembic

Bilal utilise :

`0019 → 0020 → 0021 → 0022 (mémoire proactive) → 0023 (messagerie)`

Rudolf utilise :

`0019 → 0020 → 0021 → 0022 (index documentaire)` et `0022_preventive_alerts`, fusionnés par `0023`.

Les identifiants `0022` et `0023` désignent donc des opérations différentes. Ils ne peuvent pas cohabiter tels quels. La stratégie retenue est :

1. conserver sans renumérotation les migrations Bilal déjà déployées ;
2. conserver l’identifiant distinct `0022_preventive_alerts`, rendu idempotent ;
3. ne pas republier le fichier Rudolf `0022_document_index.py` sous un faux numéro ;
4. ajouter une migration de convergence postérieure qui inspecte le schéma et crée seulement les objets manquants de la mémoire proactive, de la messagerie, de l’index documentaire et des alertes ;
5. tester quatre états : neuf, Bilal 0023, Rudolf 0023 et données remplies.

Cette migration est indispensable car une base Rudolf marquée `0023` serait sinon confondue avec une base Bilal `0023`.

### Mémoire métier

La version Rudolf des routes part d’un état antérieur et supprime les endpoints d’alias, de reconnaissance pendant la saisie, de détection dans les commentaires et de retrait d’association. La remplacer en bloc constituerait une régression. Seuls les champs de validation, la décision humaine et les alertes préventives seront portés sur l’implémentation Bilal.

### Configuration PostgreSQL

Rudolf force par défaut un nouveau schéma `framatex_bilal_v1` et un `NullPool`. Cette configuration isolait une preview Supabase, mais masquerait les données d’une installation Bilal locale utilisant le schéma courant. Elle ne sera pas appliquée par défaut. L’isolation par schéma restera optionnelle et documentée pour une préproduction neuve.

### Dépendances

- Les deux CI ciblent Python 3.12 ; le README historique annonce Python 3.11 ou ultérieur.
- Le socle commun utilise FastAPI `<1`, SQLAlchemy `2.x`, Alembic `<2`, psycopg 3, Pillow 13 et Tesseract facultatif.
- Rudolf ajoute `google-genai`, `requests`, et un fichier séparé `requirements-ocr.txt` pour PaddleOCR/PaddlePaddle.
- La consolidation conserve les plages compatibles déjà validées, ajoute Gemini au web et maintient Paddle dans l’environnement OCR facultatif.

## Sécurité observée avant fusion

- Le chatbot Rudolf ne génère ni n’exécute de SQL libre : Gemini produit un modèle Pydantic borné puis le serveur applique des requêtes prédéfinies.
- Les citations passent par les commandes et sous-dossiers visibles ; le contexte conversationnel est signé et lié à la session.
- Gemini est désactivé sans `FRAMATEX_ASSIST_GEMINI_ENABLED=1` et sans clé.
- Les extraits transmis à Gemini restent un risque de confidentialité organisationnelle : l’activation doit être soumise à une décision explicite.
- La messagerie Bilal revalide auteurs, destinataires et pièces jointes dans le worker et ne journalise pas le secret SMTP.
- L’interface de setup Rudolf est fermée par défaut ; elle devra rester inaccessible après création d’un administrateur.

## Baselines historiques et validation de la version fusionnée

- Bilal : 262 tests Python, recette globale 135/135, messagerie Chromium 11/11.
- Rudolf ajoute 15 tests Python environ, les tests chatbot/Gemini simulé, index documentaire, citations, setup initial et classificateurs reproductibles.
- V3 : excellente mesure interne mais 41/41 abstentions sur le panel externe documenté ; elle reste donc au laboratoire.
- Aucun test réel Gemini ni SMTP n’est revendiqué sans secret autorisé dans l’environnement.

Après fusion, ces références ont été remplacées par des mesures sur l’arbre unifié : 305 tests Python, 23 suites JavaScript, 139/139 contrôles globaux Chromium/API et les recettes spécialisées mémoire, email simulé, assistant, habilitations et 3D. Les trois origines de migration (neuve, Bilal 0023, Rudolf 0023) convergent vers 0024 en conservant la ligne sentinelle. Les résultats détaillés et leurs limites sont consignés dans `FINAL_TEST_REPORT.md` ; les anciennes baselines ne sont pas utilisées comme preuves.
