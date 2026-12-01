# Installation finale sous Windows

## Prérequis validés

- Windows 10/11, Python **3.12** recommandé (3.11 reste dans la plage annoncée, mais la recette finale utilise 3.12.14).
- PostgreSQL 17.x natif; aucun Docker requis.
- Tesseract facultatif pour les scans. PaddleOCR doit utiliser un environnement séparé.
- Chrome ou Edge; le lanceur peut installer Chromium Playwright pour la recette.

## Installation sans écraser les corrections locales

```powershell
git status
git stash push -u -m "sauvegarde locale avant branche finale"
git fetch origin
git switch integration/final-unified-framatex
git pull --ff-only origin integration/final-unified-framatex
git stash list
# Réappliquer uniquement si nécessaire : git stash apply stash@{0}

py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # uniquement si .env n’existe pas déjà
```

Ne remplacez jamais un `.env` existant. Le mot de passe PostgreSQL existant est accepté quelle que soit sa longueur : il doit seulement être renseigné et l’authentification doit réussir.

## Démarrage

```powershell
.\scripts\diagnose_windows.cmd
.\scripts\start_windows.cmd
```

Le lanceur vérifie PostgreSQL, applique les migrations sous verrou, démarre le serveur web et le worker email. L’indexeur est désactivé par défaut. Pour l’activer avec Tesseract :

```dotenv
FRAMATEX_DOCUMENT_INDEX_WORKER_ENABLED=true
FRAMATEX_DOCUMENT_INDEX_OCR_BACKEND=tesseract
```

Pour Paddle, créez un second venv avec `requirements-ocr.txt`, puis définissez `FRAMATEX_OCR_PYTHON=C:\...\ocr-venv\Scripts\python.exe` et le backend `paddle`.

Pour PP-StructureV3, installez ensuite `requirements-ocr-structure.txt` dans ce même venv OCR. Ce pipeline reste expérimental et ne doit pas être activé avant une validation CPU Windows dédiée.

## Sauvegarde et retour arrière

Avant toute migration : arrêter les écritures, exécuter `scripts\backup_postgresql_windows.cmd`, copier le stockage documentaire et vérifier l’archive. Le retour arrière restaure **ensemble** la base et les fichiers. La migration `0024` refuse un downgrade automatique destructif.
