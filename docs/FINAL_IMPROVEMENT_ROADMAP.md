# Feuille de route d’amélioration

| Priorité | Amélioration | Valeur | Faisabilité / coût | Risque |
|---|---|---|---|---|
| P0 avant production | Profiler et agréger le dashboard; éliminer N+1 | stabilité à 50–100 utilisateurs | moyen/élevé | régression des KPI |
| P0 | Recette Windows native + restauration complète base/fichiers | exploitation fiable | moyen | perte si procédure incomplète |
| P0 | Revue des 5xx habilitations/historique sous saturation | sécurité/disponibilité | moyen | concurrence |
| P0 | Décision DPIA et gouvernance Gemini | confidentialité | organisationnel | fuite externe |
| P1 pilote | Instrumenter les KPI avant/après | preuve de valeur | moyen | mesures biaisées |
| P1 | Tableaux de bord SQL agrégés/materialisés | performance | moyen | fraîcheur |
| P1 | Validation Paddle sur matériel Windows et corpus externe | couverture OCR | moyen | mémoire/CPU |
| P1 | Tests SMTP `test_real` avec destinataire autorisé | fiabilité communication | faible | envoi indésirable |
| P2 | Évaluer V3 sur un corpus externe représentatif | automatisation sûre | élevé | surapprentissage |
| P2 | Lecture des emails entrants avec permissions minimales | continuité communication | élevé | conformité/complexité |
| P0 recette | Rejouer la recette Windows avec le venv Paddle et mesurer CPU/RAM | fiabilité OCR | moyen | dépendance au poste |
| P1 pilote | Corriger le runtime PP-StructureV3/oneDNN puis tester un corpus de tableaux | extraction structurée | élevé | faux positifs de cellules |
| P1 pilote | Tester deux navigateurs sur la même commande et instrumenter les 409 | collaboration | faible | adoption du rechargement |

Indispensables avant démonstration : aucun bloquant connu sur les parcours testés. Avant pilote : Windows natif et sauvegarde opérateur. Avant production : performance, sécurité opérationnelle, supervision et gouvernance IA.
