# Sauvegarde et restauration locales — procédure de référence

Gratuit et 100 % local : aucun cloud, aucun stockage acheté. Le script ne modifie jamais la base en
service ni un dossier existant.

## Ce qui est sauvegardé

| Élément | Comment | Contrôle |
|---|---|---|
| Base PostgreSQL | `pg_dump` (format personnalisé, instantané cohérent) | restauration d'essai dans une base temporaire, supprimée ensuite |
| Documents (`data/files`, `data/client_order_files`) | copiés dans l'archive avec leur SHA-256 (`manifest.json`) | chaque version référencée en base doit être présente avec la bonne empreinte |
| **Non inclus** | `FRAMATEX_SECRET_KEY`, `.env`, configuration du poste | à conserver à part, de façon sécurisée |

L'archive n'est pas chiffrée : la déposer sur un support chiffré (BitLocker, disque externe chiffré).

## Commandes

```powershell
# Sauvegarde manuelle (configuration lue depuis .env ; sans -Dest : data\backups, même disque → avertissement)
scripts\backup_postgresql_windows.cmd -Dest E:\Sauvegardes-FRAMATEX -Keep 14

# Vérifier une archive (n'écrit rien dans la base en service)
python scripts\backup_framatex.py verify E:\Sauvegardes-FRAMATEX\framatex-backup-<date>.zip

# Restauration d'essai : dossier NEUF + base NOUVELLE
python scripts\backup_framatex.py restore E:\Sauvegardes-FRAMATEX\framatex-backup-<date>.zip `
       --to D:\Restauration-test --pg-database framatex_restauration_test
```

Refus volontaires (code de sortie ≠ 0, aucune écriture) : base de restauration déjà existante, dossier de
restauration déjà existant, archive altérée (empreinte différente), stockage documentaire non local
(`FRAMATEX_STORAGE_BACKEND` ≠ `local`).

## Suivi

- Chaque exécution, réussie ou non, écrit `last-backup.json` dans `data/` et dans la destination.
- `/api/ready`, consulté **depuis le poste serveur**, en donne le résumé (`checks.last_backup` : état,
  âge en heures, même disque ou non). Depuis le réseau, seul l'état global est renvoyé.
- Avertissement si la destination est sur le même disque que les données : une panne disque
  emporterait alors données et sauvegardes. Utiliser un disque externe ou un second disque.

## Sauvegarde automatique (facultative, désactivée par défaut)

```powershell
scripts\schedule_backup_windows.cmd                                   # affiche l'état, ne change rien
scripts\schedule_backup_windows.cmd -Enable -Dest E:\Sauvegardes-FRAMATEX -Time 22:30 -Keep 14
scripts\schedule_backup_windows.cmd -Disable                          # supprime la tâche
```

Tâche Windows « FRAMATEX - Sauvegarde locale », exécutée sous le compte courant quand il est connecté
(aucun mot de passe enregistré), rattrapée si le PC était éteint.

## Validé / non validé

- Validé (PostgreSQL 16 isolé, base fictive de 42 versions) : sauvegarde + vérification, restauration
  dans une base neuve (42 versions retrouvées), refus d'écrasement, détection d'une archive altérée,
  refus d'un stockage non local. Tests : `tests/test_industrial_stability.py`.
- **Non validé** : `schedule_backup_windows.ps1` et `backup_postgresql_windows.ps1` n'ont pas été exécutés
  sur un poste Windows dans ce lot ; à essayer sur le poste pilote avant de s'y fier. Aucune donnée réelle
  n'a été sauvegardée ni restaurée.
