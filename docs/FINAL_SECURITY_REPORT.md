# Rapport final de sécurité

## Contrôles validés

- Sessions Client et internes séparées, écriture protégée par `X-Framatex-Request`, révocation et refus après déconnexion.
- Autorisation serveur par commande, sous-dossier et action; accès direct refusé même si le bouton est masqué.
- Isolation Client A/B sur demandes, documents et publications.
- Recherche, citations du chatbot, compteurs et mémoire limités au périmètre lisible.
- Pièces jointes email limitées aux versions explicitement publiables; secrets absents des réponses et journaux.
- Plans Gemini validés par Pydantic, contexte conversationnel signé, aucune exécution de SQL généré.
- Empreintes SHA-256, conservation des versions, audit des décisions et suppression physique contrôlée.

Une fuite fonctionnelle trouvée pendant la consolidation a été corrigée : une note mémoire d’une commande restreinte pouvait apparaître dans les alertes d’un ancien rôle possédant un droit couleur global. `note_visible` exige maintenant à la fois l’accès effectif à la commande et au sous-dossier. Un test de non-régression couvre ce cas.

## Analyse automatisée

- `pip-audit` : **0 vulnérabilité connue** sur 51 dépendances résolues.
- Bandit : 0 résultat de sévérité haute, 25 moyens, 544 faibles. Les moyens sont des détections conservatrices : identifiants SQL choisis dans des listes fixes, schéma validé par expression régulière, chemins `/tmp` imposés par Vercel et faux positifs dus à une variable locale appelée `requests`. Ils sont consignés, pas présentés comme supprimés.
- Ruff : 1 288 constats sur l’ensemble historique, majoritairement style/imports et règles FastAPI `Depends`; ce n’est pas une preuve de vulnérabilité. Une remise en forme générale n’a pas été faite afin de ne pas créer une refonte hors mission.

## Risques restants

- Activer Gemini peut transmettre des extraits autorisés à un fournisseur externe : décision juridique et DPIA nécessaires.
- Vercel exige HTTPS, cookies sécurisés, stockage privé et workers externes.
- La sécurité du poste Windows, de PostgreSQL, de la boîte SMTP et des sauvegardes reste une responsabilité d’exploitation.
- Le débit à 100 utilisateurs n’est pas acceptable pour la production (voir performance).
