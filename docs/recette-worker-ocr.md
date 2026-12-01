# Worker d’indexation documentaire en recette

Sur l’hôte du worker, chargez les variables de la base et du stockage de recette dans l’environnement du service. Pour la Preview Vercel, vérifiez le schéma `framatex_bilal_preview_v1`, `VERCEL_ENV=preview` et le préfixe de stockage effectivement utilisé par l’application avant de démarrer. Pour une recette locale, utilisez `FRAMATEX_BILAL_DB_SCHEMA=frama_recette` et `FRAMATEX_STORAGE_BACKEND=local`. L’API et le worker doivent partager le même stockage.

```sh
python -m pip install -r requirements-ocr.txt
tesseract --list-langs  # fra et eng doivent être présents
python -m app.db status
python -m app.db upgrade
python -m app.db status
OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -m app.document_index_worker --ocr paddle
```

Lancez la dernière commande sous le superviseur de l’hôte. Arrêtez le service via ce superviseur ou avec SIGTERM en lancement manuel. Après une interruption, une tâche déjà revendiquée redevient éligible à l’expiration de son bail, au minimum 15 minutes après la revendication. Une tâche interrompue à sa dernière tentative peut passer en échec et nécessiter un retraitement explicite.

```sh
python -m app.document_index_worker --once --ocr tesseract
python -m app.document_index_worker --once --retry
python -m app.document_index_worker --once --reindex
```

`--retry` remet en file les tâches en échec ou partielles sans bail actif. `--reindex` remet aussi en file les tâches terminées et reconstruit les passages. Le démarrage crée les tâches manquantes pour les versions historiques encore actives. Vérifiez la file via une connexion utilisant le schéma de recette.

```sql
SELECT current_schema(), (SELECT version_num FROM alembic_version);
SELECT status, count(*) FROM document_index_jobs GROUP BY status ORDER BY status;
SELECT version_id, status, attempts, available_at
FROM document_index_jobs
WHERE status IN ('pending', 'processing', 'failed', 'partial')
ORDER BY available_at NULLS LAST;
```

En recette locale sur PostgreSQL 18, quatre PDF synthétiques ont été publiés par l’API. La seconde page était uniquement une image. PaddleOCR 3.4.1 avec PaddlePaddle 3.3.1 a lu « Quartzpalmeraie » et Tesseract 5.5 avec `fra` et `eng` a lu « Quartzmandarine ». Le chatbot a cité la version attendue et la page 2 a été rendue en PNG par l’API d’aperçu. Après réindexation, chaque PDF vérifié comptait deux passages. Le premier essai Tesseract sous la limite mémoire de l’analyse a renvoyé une page illisible. Avec `OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1`, la lecture a réussi sous la même limite de 768 Mio.

Le rapport d’indexation conserve `ocr_engine` dans les sources OCR. Une lecture partielle peut aussi se repérer par les limitations du rapport et par l’absence de la page attendue, y compris si l’index contient déjà des passages natifs.

Le repli réel a été testé sur « Quartzcombava » avec une limite mémoire volontairement insuffisante pour PaddleOCR. Le rapport a enregistré le moteur Tesseract et l’avertissement de repli. Pour la reprise, un travail historique a été remis en file, revendiqué, puis son bail a été expiré manuellement sur la base locale pour accélérer le test.

## Retour arrière applicatif

L’essai sur `frama_recette` a démarré le code du commit `102cdcb` avec la migration automatique désactivée. L’application a refusé de démarrer car elle attend `0021` et la base est en `0022`. Cet essai de démarrage n’a pas modifié la révision. Un retour Vercel seul échouerait avec ce binaire et cette base.

Avant une mise en ligne, relever le SHA du déploiement de départ et sauvegarder ensemble le schéma PostgreSQL et les fichiers. Vérifier la restauration sur un environnement distinct. Après migration et déploiement, vérifier la connexion, les droits, une question métier, le dépôt d’une pièce de recette, l’indexation, sa citation et la file. Si un retour est nécessaire, arrêter le worker et suspendre les écritures avant d’évaluer la restauration de la sauvegarde et les écritures intervenues depuis. La restauration complète n’a pas été testée lors de cet essai.
