# Validation Windows finale

## État exécuté ici

Le poste Windows natif n'est pas disponible dans l'environnement QA. Aucune donnée locale, aucun `.env` utilisateur et aucun stockage documentaire réel n'ont été touchés. PostgreSQL 17 a été validé sous Linux avec les mêmes migrations et variables de connexion.

## Procédure à exécuter sur le poste autorisé

```powershell
git fetch origin
git switch fix/final-platform-quality-assurance
git pull --ff-only origin fix/final-platform-quality-assurance
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts\windows_preflight.py all
.\scripts\start_windows.cmd
```

Vérifier ensuite `http://127.0.0.1:8000/api/health`, le journal de supervision,
les workers email/OCR, puis rejouer `docs/FINAL_ACCEPTANCE_TEST_PLAN.md` à
1440 et 390 px. Pour PaddleOCR, utiliser uniquement le venv séparé documenté
dans `requirements-ocr.txt` et conserver le repli Tesseract actif.

## Critères de sortie Windows

- PostgreSQL natif joignable, extensions `unaccent` et `pg_trgm` présentes.
- Migration idempotente jusqu'à 0024, sauvegarde vérifiée avant toute recette.
- Aucun mot de passe, `.env` ou fichier documentaire remplacé.
- Serveur et workers restent vivants après redémarrage ; une interruption est
  signalée comme reprise ou état incertain, jamais comme succès silencieux.
- SMTP réel uniquement avec un destinataire explicitement autorisé.
