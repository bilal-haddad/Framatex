# Guide de déploiement

## Local/pilote

Utiliser PostgreSQL 17 et un stockage privé sauvegardé. Exécuter `python -m app.db check`, puis `python -m app.db upgrade`. Vérifier `/api/health`, les journaux du web, de l’email et de l’indexeur.

Variables minimales : `DATABASE_URL`, `FRAMATEX_SECRET_KEY`, `FRAMATEX_DATA_DIR`. En HTTPS : `FRAMATEX_COOKIE_SECURE=1` et une origine publique exacte.

## Préproduction

Créer une base et un stockage dédiés, sans copie non anonymisée. `FRAMATEX_DB_SCHEMA` est autorisé uniquement pour une installation neuve isolée. Exécuter la recette de migration, les tests API/Chromium et une restauration de sauvegarde avant d’ouvrir les accès.

## Vercel/Supabase

Vercel peut servir le web stateless, mais pas les workers persistants. Il faut : PostgreSQL/Supabase, `FRAMATEX_DB_SCHEMA` privé, bucket Supabase privé et secret serveur. Déployer email/OCR sur un hôte de workers séparé partageant PostgreSQL et le stockage. Ne jamais utiliser `/tmp` comme stockage documentaire durable.

## Gemini et SMTP

Gemini reste désactivé sans décision de confidentialité. SMTP reste en `simulation` tant que l’expéditeur, les destinataires de test et les secrets ne sont pas autorisés. Passer d’abord à `test_real`; une acceptation SMTP ne prouve pas la réception.

## Santé et observabilité

Surveiller : latence p95, erreurs 5xx, saturation du pool, verrous PostgreSQL, taille des files email/OCR, âges des jobs, stockage disponible, dernières sauvegardes et événements d’audit. Une alerte doit être déclenchée si un worker ne met plus à jour son heartbeat.
