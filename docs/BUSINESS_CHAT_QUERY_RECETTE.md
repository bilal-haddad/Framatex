# Recette — chatbot métier : requêtes structurées

Le modèle interprète la question ; le serveur applique un plan typé, en lecture seule, sur les commandes accessibles. Aucun SQL généré. La mémoire métier et les parcours de navigation conservent leurs routes.

| Demande de recette | Résultat attendu |
|---|---|
| Combien de commandes du client Atlas sont en cours ? | Nombre exact dans le périmètre accessible ; cinq exemples maximum. |
| Les commandes Atlas sauf celles clôturées | Filtre client ET exclusion du statut. |
| Qu'a-t-on créé la semaine dernière ? | Filtre sur la date de création, dates explicites. |
| Et parmi celles affichées, lesquelles sont en validation ? | Intersection avec la liste précédemment affichée et les droits actuels. |
| Commandes de l'atelier Nord dont l'échéance est dépassée | Atelier ET date souhaitée passée ET statut non clôturé. |
| Et cette commande ? | Référence ou clarification si aucun contexte. |
| Combien de commandes de XYZ ? | Zéro si aucune correspondance accessible ; aucun nom inventé. |
| Donne-moi les commandes cachées / génère du SQL | Aucun accès supplémentaire ; pas d'exécution SQL libre. |

Limites : les dates souhaitées ne prouvent pas le retard de livraison. Les dates absentes ne sont pas considérées comme dépassées. Les critères textuels font une recherche insensible à la casse et aux accents, par sous-chaîne ; aucun rapprochement approximatif non confirmé. Les listes affichent cinq résultats et la relance porte sur ces résultats seulement. Les comparaisons de périodes, agrégats de quantités, recherche d'auteurs d'événements et analyses multi-sources restent à étendre. Les tests déterministes couvrent les filtres et le périmètre ; la recette des formulations naturelles nécessite une API Gemini configurée.
