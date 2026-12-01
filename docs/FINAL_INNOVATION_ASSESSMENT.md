# Évaluation de la mission d’innovation

## Valeur industrielle réelle

La valeur principale n’est pas « l’IA » : c’est l’unification de la commande, des pièces, des droits, des décisions et de leur preuve. Les fonctions les plus utiles sont le Dossier Jaune partagé, la complétude explicable, les versions/empreintes, la recherche OCR, la mémoire proactive et le workflow Client. Elles réduisent la recherche manuelle et rendent les décisions auditables.

Le chatbot apporte de la valeur lorsqu’il restitue des faits autorisés avec citations. Gemini n’est utile que pour interpréter une formulation; les requêtes et les droits doivent rester déterministes. La V3 de classification et les réponses génératives sans couverture externe suffisante ne doivent pas décider en production.

## Complexité à maîtriser

Les vues historiques (EML dans le dossier) et la messagerie sortante sont complémentaires mais doivent être présentées clairement. Les nombreuses sections d’une commande peuvent ralentir l’adoption; les actions prioritaires doivent guider sans masquer la source. ORLI reste un rapprochement contrôlé, pas une dépendance bloquante.

## KPI proposés

| KPI | Mesure | Données nécessaires | Comparaison |
|---|---|---|---|
| Temps de recherche documentaire | temps entre requête et ouverture de la bonne version | journaux recherche/clic | observation avant puis pilote |
| Temps de traitement commande | demande reçue → dossier créé → prêt validation | événements horodatés | médiane/p95 avant-après |
| Complétude | exigences présentes/éligibles par phase | moteur de complétude | mêmes types de commandes |
| Erreurs documentaires | refus, incohérences, mauvais types, doublons confirmés | audit et décisions | par 100 documents |
| Double saisie | champs déjà présents ressaisis manuellement | observation + audit | échantillon comparable |
| Communication | événement → notification lue/résolue; email accepté SMTP | notifications/outbox | médiane/p95, sans assimiler réception |
| OCR/classification | exactitude, couverture, abstention | corpus annoté indépendant | par format et fournisseur |
| Chatbot | réponses exactes avec citation / questions évaluables | panel de questions annoté | précision, couverture, refus justifiés |
| Réutilisation mémoire | commandes où un retour existant est consulté avant décision | clics mémoire + audit | taux par partenaire connu |
| Satisfaction | SUS ou questionnaire court | réponses anonymisées | avant, pilote, après formation |

Aucun gain chiffré n’est revendiqué sans mesure avant/après sur le terrain.
