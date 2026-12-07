<# Recette LAN temporaire. Aucun fichier .env, pare-feu ou PostgreSQL n'est modifié. #>
[CmdletBinding()]
param([ValidateRange(1,65535)][int]$Port = 8000, [switch]$Demo, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
  Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
  Sort-Object -Property InterfaceMetric | Select-Object -First 1 -ExpandProperty IPAddress
if (-not $ip) { throw 'IPv4 Wi-Fi/Ethernet privée introuvable. Connectez le PC et le téléphone au même réseau privé.' }
$saved = @{}
foreach($name in 'FRAMATEX_RUNTIME_HOST','FRAMATEX_PUBLIC_BASE_URL','FRAMATEX_EMAIL_MODE','FRAMATEX_EMAIL_AUTOMATION_ENABLED','FRAMATEX_ASSIST_GEMINI_ENABLED') { $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
  $env:FRAMATEX_RUNTIME_HOST = '0.0.0.0'
  $env:FRAMATEX_PUBLIC_BASE_URL = "http://${ip}:$Port"
  $env:FRAMATEX_EMAIL_MODE = 'simulation'
  $env:FRAMATEX_EMAIL_AUTOMATION_ENABLED = '0'
  $env:FRAMATEX_ASSIST_GEMINI_ENABLED = '0'
  Write-Host "RECETTE MOBILE PRIVÉE : ouvrez http://${ip}:$Port/espace-framatex sur le téléphone." -ForegroundColor Cyan
  Write-Host 'Si Windows le demande, autorisez Python uniquement sur Réseaux privés. Refusez Réseaux publics.' -ForegroundColor Yellow
  Write-Host 'PostgreSQL reste en écoute locale ; Ctrl+C ferme immédiatement le serveur accessible au Wi-Fi.' -ForegroundColor Yellow
  $args = @('-Port',$Port)
  if ($Demo) { $args += '-Demo' }
  if ($NoBrowser) { $args += '-NoBrowser' }
  & (Join-Path $PSScriptRoot 'start_postgresql_windows.ps1') @args
  exit $LASTEXITCODE
} finally {
  foreach($name in $saved.Keys) { if ($null -eq $saved[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue } else { Set-Item "Env:$name" $saved[$name] } }
}
