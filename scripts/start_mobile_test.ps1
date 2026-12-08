<# Recette LAN temporaire. Aucun fichier .env, pare-feu ou PostgreSQL n'est modifié. #>
[CmdletBinding()]
param([ValidateRange(1,65535)][int]$Port = 8000, [switch]$Demo, [switch]$NoBrowser,
      # Nom lisible facultatif (mDNS gratuit, reseau prive) : -LocalName framatex -> http://framatex.local:<port>/
      [ValidatePattern('^$|^[A-Za-z0-9]([A-Za-z0-9-]{0,38}[A-Za-z0-9])?$')][string]$LocalName = '')
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'launcher_parameters.ps1')

if (-not $Demo) {
  throw 'Le mode mobile exige -Demo : il utilise uniquement la base PostgreSQL et le stockage de recette configurés dans .env.'
}

# Ne retenir qu'une interface active, reliée à une passerelle et classée
# « Privé » par Windows. Cela évite de choisir par erreur un VPN ou une
# interface virtuelle lorsque plusieurs IPv4 sont présentes.
$profiles = @(Get-NetConnectionProfile -ErrorAction Stop |
  Where-Object { $_.NetworkCategory -eq 'Private' })
$candidates = @(Get-NetIPConfiguration -ErrorAction Stop |
  Where-Object {
    $_.NetAdapter.Status -eq 'Up' -and $_.IPv4DefaultGateway -and
    ($profiles.InterfaceIndex -contains $_.InterfaceIndex) -and $_.IPv4Address
  } |
  ForEach-Object {
    $address = $_.IPv4Address | Where-Object {
      $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*'
    } | Select-Object -First 1
    if ($address) {
      $metric = (Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty InterfaceMetric)
      if (-not $metric) { $metric = 9999 }
      [pscustomobject]@{
        IPAddress = $address.IPAddress
        InterfaceIndex = $_.InterfaceIndex
        InterfaceAlias = $_.InterfaceAlias
        InterfaceMetric = $metric
      }
    }
  } | Sort-Object InterfaceMetric)
$selected = $candidates | Select-Object -First 1
if (-not $selected) {
  throw 'Aucune IPv4 d''une interface classée Réseau privé et reliée à une passerelle n''a été trouvée. Connectez le PC et le téléphone au même Wi-Fi privé.'
}
$ip = $selected.IPAddress
$mobileBase = "http://${ip}:$Port"
$saved = @{}
foreach($name in 'FRAMATEX_RUNTIME_HOST','FRAMATEX_PUBLIC_BASE_URL','FRAMATEX_EMAIL_MODE','FRAMATEX_EMAIL_AUTOMATION_ENABLED','FRAMATEX_ASSIST_GEMINI_ENABLED','FRAMATEX_DOCUMENT_GEMINI_ENABLED','FRAMATEX_DOCUMENT_GEMINI_ALLOW_TRANSMISSION','FRAMATEX_LOCAL_NAME') {
  $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process')
}
try {
  # start_postgresql_windows.ps1 réapplique exactement ces valeurs après ses
  # deux appels à Import-FramatexEnv : un .env existant ne peut pas les écraser.
  $env:FRAMATEX_RUNTIME_HOST = '0.0.0.0'
  $env:FRAMATEX_PUBLIC_BASE_URL = $mobileBase
  $env:FRAMATEX_EMAIL_MODE = 'simulation'
  $env:FRAMATEX_EMAIL_AUTOMATION_ENABLED = '0'
  $env:FRAMATEX_ASSIST_GEMINI_ENABLED = '0'
  $env:FRAMATEX_DOCUMENT_GEMINI_ENABLED = '0'
  $env:FRAMATEX_DOCUMENT_GEMINI_ALLOW_TRANSMISSION = '0'
  $env:FRAMATEX_LOCAL_NAME = $LocalName.ToLowerInvariant()   # vide = desactive (choix par defaut)
  if ($LocalName) { Write-Host "Nom lisible demande : http://$($LocalName.ToLowerInvariant()).local:$Port/ (si le reseau et l'appareil le prennent en charge ; l'adresse IP reste valable)." -ForegroundColor Cyan }
  Write-Host "RECETTE MOBILE PRIVÉE : $($selected.InterfaceAlias) ($($selected.IPAddress)) ; ouvrez ${mobileBase}/espace-framatex sur le téléphone." -ForegroundColor Cyan
  Write-Host 'Si Windows le demande, autorisez Python uniquement sur Réseaux privés. Refusez Réseaux publics.' -ForegroundColor Yellow
  Write-Host 'Base PostgreSQL et stockage de recette isolés ; PostgreSQL reste en écoute locale. Ctrl+C ferme immédiatement le serveur accessible au Wi-Fi.' -ForegroundColor Yellow
  $launch = New-FramatexMobileTestLaunchParameters -Port $Port -PublicBaseUrl $mobileBase -NoBrowser:$NoBrowser
  & (Join-Path $PSScriptRoot 'start_postgresql_windows.ps1') @launch
  exit $LASTEXITCODE
} finally {
  foreach($name in $saved.Keys) {
    if ($null -eq $saved[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
    else { Set-Item "Env:$name" $saved[$name] }
  }
}
