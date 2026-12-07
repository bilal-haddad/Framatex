<# Sauvegarde locale automatique FRAMATEX (facultative, DÉSACTIVÉE par défaut).
   Sans option : affiche l'état de la tâche planifiée et ne modifie rien.
     scripts\schedule_backup_windows.cmd                      → état
     scripts\schedule_backup_windows.cmd -Enable -Dest E:\Sauvegardes-FRAMATEX -Time 22:30 -Keep 14
     scripts\schedule_backup_windows.cmd -Disable             → supprime la tâche
   La tâche s'exécute sous le compte Windows courant, uniquement quand il est connecté : aucun mot de passe
   n'est enregistré dans le Planificateur. Une sauvegarde manquée (PC éteint) est rattrapée à la reconnexion.
   Chaque exécution appelle backup_postgresql_windows.ps1 : pg_dump + documents + vérification par
   restauration dans une base temporaire ; résultat dans data\last-backup.json. Gratuit, 100 % local. #>
param([switch]$Enable, [switch]$Disable, [string]$Time = '22:30', [string]$Dest = '', [int]$Keep = 14)
$ErrorActionPreference = 'Stop'
$TaskName = 'FRAMATEX - Sauvegarde locale'
$Root = Split-Path -Parent $PSScriptRoot
if ($Enable -and $Disable) { throw 'Choisir -Enable ou -Disable, pas les deux.' }

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Disable) {
  if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; Write-Host "Tâche « $TaskName » supprimée." }
  else { Write-Host 'Aucune sauvegarde automatique n''était planifiée.' }
  exit 0
}
if (-not $Enable) {
  if ($existing) {
    $info = Get-ScheduledTaskInfo -TaskName $TaskName
    Write-Host "Sauvegarde automatique ACTIVE : prochaine exécution $($info.NextRunTime), dernière $($info.LastRunTime) (code $($info.LastTaskResult))."
  } else {
    Write-Host 'Sauvegarde automatique DÉSACTIVÉE (choix par défaut). Pour l''activer :'
    Write-Host '  scripts\schedule_backup_windows.cmd -Enable -Dest <dossier sur un autre disque> [-Time 22:30] [-Keep 14]'
  }
  $status = Join-Path $Root 'data\last-backup.json'
  if (Test-Path -LiteralPath $status) { Write-Host "Dernière sauvegarde : $(Get-Content -LiteralPath $status -Raw -Encoding UTF8)" }
  exit 0
}

if ($Time -notmatch '^([01]\d|2[0-3]):[0-5]\d$') { throw 'Heure attendue au format HH:MM (ex. 22:30).' }
if ($Keep -lt 1 -or $Keep -gt 365) { throw '-Keep doit être compris entre 1 et 365.' }
if (-not $Dest) { $Dest = Join-Path $Root 'data\backups' }
$Dest = [System.IO.Path]::GetFullPath($Dest)
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
if ((Split-Path -Qualifier $Dest) -eq (Split-Path -Qualifier $Root)) {
  Write-Warning 'La destination est sur le même disque que FRAMATEX : une panne de ce disque détruirait aussi les sauvegardes. Préférez un disque externe ou un autre lecteur.'
}
$script = Join-Path $PSScriptRoot 'backup_postgresql_windows.ps1'
$arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -Dest `"$Dest`" -Keep $Keep"
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
  -Description 'Sauvegarde locale FRAMATEX (PostgreSQL + documents), vérifiée par restauration. Désactivable : schedule_backup_windows.cmd -Disable' -Force | Out-Null
Write-Host "Sauvegarde automatique planifiée chaque jour à $Time vers $Dest (conservation : $Keep archives)."
Write-Host 'Test immédiat conseillé : scripts\backup_postgresql_windows.cmd -Dest "<même dossier>"'
