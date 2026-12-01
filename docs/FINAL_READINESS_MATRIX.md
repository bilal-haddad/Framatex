# Matrice de préparation à la recette

| Fonctionnalité | Implémentée | Intégrée | Testée | Conditions réelles | État |
|---|---:|---:|---:|---:|---|
| Dossier Jaune, Client, habilitations | Oui | Oui | Oui, Chromium/API | Windows à rejouer | Validée recette |
| Notifications et outbox | Oui | Oui | Oui, simulation/idempotence | SMTP réel absent | Simulée pour email |
| Mémoire proactive | Oui | Oui | Oui, Chromium | Données internes contrôlées | Validée recette |
| OCR natif/Tesseract | Oui | Oui | Oui | Scans fictifs | Validée recette |
| PaddleOCR | Oui, worker isolé | Oui | Oui, fixture réel | Windows/RAM à confirmer | Validée sous condition |
| PP-StructureV3 | Installé | Non activé | Échec CPU documenté | Runtime compatible manquant | Expérimentale bloquée |
| Chatbot borné | Oui | Oui | Oui, Gemini simulé/repli local | Gemini réel non autorisé | Validée sans IA externe |
| Agent de prise en main | Oui | Oui | Oui, Chromium | Actions sensibles toujours humaines | Validée recette |
| Synchronisation multi-onglets | Oui | Oui | Oui, polling/BroadcastChannel | Deux navigateurs Windows à rejouer | Validée partielle |
| Concurrence fiche commande | Oui | Oui | Oui, 409 stale revision | Charge multi-utilisateurs à rejouer | Corrigée |
| Performance 100 utilisateurs | Oui | Oui | Mesurée | Critère échoué | NO-GO production |
| Démarrage Windows | Oui | Oui | Scripts inspectés | Poste Windows requis | Non testé natif |

Légende : `Validée recette` ne signifie pas `validée production`.
