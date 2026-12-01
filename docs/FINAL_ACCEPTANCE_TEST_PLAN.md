# Plan d’acceptation finale Windows

## Préparation

```powershell
git fetch origin
git switch integration/final-framatex-release-candidate
git pull --ff-only origin integration/final-framatex-release-candidate
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts\windows_preflight.py all
```

Conserver le `.env` existant, arrêter les écritures et faire la sauvegarde PostgreSQL + `data\files` avant migration.

## Scénarios obligatoires

1. Démarrer `.\scripts\start_windows.cmd` et vérifier `/api/health`.
2. Créer une commande, affecter deux collaborateurs, ouvrir depuis deux navigateurs.
3. Modifier simultanément la fiche : le second navigateur doit recevoir 409 puis recharger la révision.
4. Déposer PDF natif, scan, image, Excel, Word et EML ; vérifier les sources et l’obligation de validation humaine.
5. Activer le worker Tesseract ; puis tester le venv Paddle avec `FRAMATEX_OCR_PYTHON` et conserver les journaux CPU/RAM.
6. Simuler une panne worker, vérifier le lease expiré et la reprise sans doublon.
7. Tester notifications, mémoire, chatbot, email simulation et droits Client/technicien.
8. Rejouer les résolutions 1920, 1440, 1024, 820 et 390 px.

## Critère de sortie

La recette fonctionnelle peut commencer si les P0 sont verts et les bases restent isolées. Le passage pilote exige en plus sauvegarde/restauration Windows, deux navigateurs simultanés et observation des p95. Aucun email réel ne doit être envoyé sans destinataire explicitement autorisé.
