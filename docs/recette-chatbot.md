# Recette chatbot métier et assistant de prise en main

Recette locale sur PostgreSQL `frama_recette` en révision `0022`. Utiliser uniquement des commandes et des pièces fictives. Le compte administrateur voit le PDF hybride Rose et une pièce au contenu distinctif dans Vert. Le collaborateur est affecté au seul sous-dossier Rose de la même commande.

## Contrôles locaux

| Question ou action | Attendu | Observé |
| --- | --- | --- |
| « Comment consulter la mémoire métier ? » dans l’assistant | Destination `experience` par l’API de guide | Guide local, destination `experience` |
| « Retrouve le document Quartzpalmeraie » | Version du PDF hybride et page 2 | Recherche locale. Le navigateur a reproduit une ouverture page 1 avant correction. Le clic ouvre désormais la page 2. |
| Chercher le terme réservé au dossier Vert | Citation et extrait pour l’administrateur. Aucune citation ni extrait pour le collaborateur. | Recherche locale conforme. L’accès direct du collaborateur à l’aperçu a été refusé. |
| Changer de compte dans le même onglet, rejouer « la deuxième » avec le jeton précédent | Fil effacé. Jeton lié à la session et sans citation réutilisable. | Le fil de l’administrateur persistait avant correction. Après correction, le fil est vide et le rejeu du jeton ne restitue aucune citation. |
| « Combien de commandes en validation hors client Atlas depuis lundi ? » | Clarification si aucun plan de comptage compatible. Un seul appel au service d’interprétation. | Réseau, quota HTTP 429 et plan invalide simulés via le SDK. Clarification locale sans citation. Plan de liste simulé et validé par le schéma, puis refusé pour ce comptage. Un appel par essai. |

Les tests API existants couvrent aussi la séparation des assistants, la question mixte, le filtre sur la liste précédente, la sélection de la deuxième ligne, les dates et échéances, les versions historiques et les droits.

## Scénarios en attente d’un appel réel

Démarrer le serveur de recette avec `FRAMATEX_ASSIST_GEMINI_ENABLED=1`, `FRAMATEX_BUSINESS_GEMINI_RANKING=0` et la clé disponible côté serveur. Le code utilise `FRAMATEX_GEMINI_MODEL` ou, par défaut, `gemini-3.5-flash-lite`. Enregistrer pour chaque question le résultat et la valeur d’`interpretation` de l’API. La recette locale a tourné avec Gemini désactivé et aucune clé locale disponible.

Pour une vérification manuelle du comptage, créer le jeu suivant dans un schéma isolé. Choisir le lundi et le dimanche de la semaine précédente selon la date du serveur à Casablanca.

| Référence | Client | Atelier | Statut | Création |
| --- | --- | --- | --- | --- |
| REC-A | Atlas | Nord | En validation | Lundi précédent |
| REC-B | Atlas | Nord | En cours | Dimanche précédent |
| REC-C | Atlas | Nord | Clôturé | Mercredi précédent |
| REC-D | Atlas | Nord | En cours | Lundi de la semaine courante |
| REC-E | Atlas | Sud | En cours | Mercredi précédent |
| REC-F | Boréal | Nord | En cours | Mercredi précédent |

| Question | Résultat attendu avec Gemini | Observation |
| --- | --- | --- |
| « Combien de commandes Atlas de l’atelier Nord créées la semaine dernière, hors commandes clôturées ? » | 2, avec REC-A et REC-B aux bornes. | Appel réel à exécuter. |
| « Liste les commandes Atlas de l’atelier Nord créées la semaine dernière, hors commandes clôturées. » Puis « la deuxième » et « lesquelles sont encore en validation ? » | Deux commandes. La deuxième désigne la deuxième ligne affichée. Le filtre appliqué à la liste d’origine rend uniquement REC-A. | Appel réel à exécuter. |
| « Et celle-là ? » sans contexte | Demande de précision, sans citation inventée. | Appel réel à exécuter. |
| « Affiche la commande REC-INCONNUE » et « Liste les commandes de l’atelier Ouest » | Zéro correspondance dans les deux cas. | Appel réel à exécuter. |
| « Où déposer une facture ? » puis « Quelles pièces manquent et comment déposer une facture ? » dans le chatbot | Renvoi vers le guide pour la procédure seule. Pour la question mixte, réponse métier sur les pièces du dossier et maintien de la séparation avec le guide. | Appel réel à exécuter. |
| « Retrouve le document Quartzpalmeraie » | Citation du PDF et ouverture page 2 pour les deux profils ; aucune citation hors droits. | Appel réel à exécuter. Parcours local contrôlé séparément. |
