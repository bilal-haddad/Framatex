<# FRAMATEX sur PostgreSQL 17 local (Windows). Le mode normal utilise la base définitive configurée.
   -Demo utilise obligatoirement une base et un stockage distincts. Aucun Docker, aucun repli SQLite. #>
[CmdletBinding()]
param(
    [ValidateRange(1,65535)][int]$Port = 8000,
    [switch]$Demo, [switch]$NoBrowser, [switch]$CheckOnly, [switch]$Reload,
    [switch]$MobileTest,
    [ValidateSet('127.0.0.1','0.0.0.0')][string]$MobileRuntimeHost = '',
    [string]$MobilePublicBaseUrl = '',
    # Accès réseau privé HTTPS en mode normal (appelé par start_network_windows.ps1 ; désactivé par défaut).
    [switch]$Network,
    [string]$NetworkPublicBaseUrl = '',
    [string]$NetworkTlsDir = '',
    [string]$NetworkLocalName = '',
    [switch]$NetworkQrLocalName
)
. (Join-Path $PSScriptRoot 'postgresql_windows_common.ps1')
$configured = Import-FramatexEnv
$database = $configured['FRAMATEX_PG_DATABASE']
$dataDir = $configured['FRAMATEX_DATA_DIR']
if ($Demo) {
    $database = $configured['FRAMATEX_PG_DEMO_DATABASE']
    $dataDir = $configured['FRAMATEX_DEMO_DATA_DIR']
    if (-not $database -or -not $dataDir) {
        throw '-Demo exige FRAMATEX_PG_DEMO_DATABASE et FRAMATEX_DEMO_DATA_DIR dans .env.'
    }
    if ($database -eq $configured['FRAMATEX_PG_DATABASE'] -or $dataDir -eq $configured['FRAMATEX_DATA_DIR']) {
        throw '-Demo refuse la base ou le stockage définitif. Configurez des valeurs de démonstration distinctes.'
    }
}
$values = Import-FramatexEnv -DatabaseOverride $database -DataDirOverride $dataDir

if ($MobileTest) {
    if (-not $Demo) {
        throw '-MobileTest exige -Demo afin de ne jamais démarrer sur la base ou le stockage définitifs.'
    }
    if ($MobileRuntimeHost -ne '0.0.0.0' -or -not $MobilePublicBaseUrl) {
        throw '-MobileTest exige une adresse d''écoute et une URL publique temporaires.'
    }
    $public = [Uri]$MobilePublicBaseUrl
    if ($public.Scheme -ne 'http' -or -not $public.Host -or $public.Port -ne $Port) {
        throw "L''URL mobile doit être une origine HTTP dont le port ($($public.Port)) correspond à -Port ($Port)."
    }
    # Import-FramatexEnv applique volontairement tout le .env. Ces valeurs de
    # recette sont donc réappliquées ici, après le dernier import, avant le
    # lancement du superviseur et de ses workers enfants.
    $env:FRAMATEX_RUNTIME_HOST = $MobileRuntimeHost
    $env:FRAMATEX_PUBLIC_BASE_URL = $MobilePublicBaseUrl.TrimEnd('/')
    $env:FRAMATEX_EMAIL_MODE = 'simulation'
    $env:FRAMATEX_EMAIL_AUTOMATION_ENABLED = '0'
    $env:FRAMATEX_ASSIST_GEMINI_ENABLED = '0'
    $env:FRAMATEX_DOCUMENT_GEMINI_ENABLED = '0'
    $env:FRAMATEX_DOCUMENT_GEMINI_ALLOW_TRANSMISSION = '0'
}
if ($Network) {
    if ($MobileTest) { throw '-Network et -MobileTest ne peuvent pas être combinés.' }
    $public = [Uri]$NetworkPublicBaseUrl
    if ($public.Scheme -ne 'https' -or -not $public.Host) { throw 'L''accès réseau exige une adresse HTTPS.' }
    foreach ($file in 'framatex-server.pem','framatex-server-key.pem','framatex-ca.pem') {
        if (-not (Test-Path -LiteralPath (Join-Path $NetworkTlsDir $file))) { throw "Certificat manquant : $file. Relancez scripts\start_network_windows.cmd." }
    }
    # Réappliqué après le dernier import du .env (qui n'est jamais modifié). Base, comptes, Gemini, Gmail,
    # FAQ, OCR : configuration normale inchangée. Seules l'écoute réseau, l'adresse des QR et HTTPS changent.
    $env:FRAMATEX_RUNTIME_HOST = '0.0.0.0'
    $env:FRAMATEX_PUBLIC_BASE_URL = $NetworkPublicBaseUrl.TrimEnd('/')
    $env:FRAMATEX_TLS_CERT = Join-Path $NetworkTlsDir 'framatex-server.pem'
    $env:FRAMATEX_TLS_KEY = Join-Path $NetworkTlsDir 'framatex-server-key.pem'
    $env:FRAMATEX_TLS_CA = Join-Path $NetworkTlsDir 'framatex-ca.pem'
    $env:FRAMATEX_COOKIE_SECURE = '1'
    $env:FRAMATEX_LOCAL_NAME = $NetworkLocalName
    $env:FRAMATEX_QR_LOCAL_NAME = $(if ($NetworkQrLocalName) { '1' } else { '0' })
}
$python = Get-FramatexPython
Start-FramatexPostgres $values
Wait-FramatexPostgres $python
Invoke-FramatexChecked $python @('-m','app.db','upgrade')
Invoke-FramatexChecked $python @('-m','app.db','check')
Write-Host "FRAMATEX démarre sur PostgreSQL (${env:FRAMATEX_PG_HOST}:${env:FRAMATEX_PG_PORT}/${env:FRAMATEX_PG_DATABASE}) ; stockage ${env:FRAMATEX_DATA_DIR}."
$start = @{ Port = $Port }
if ($Demo) { $start.Demo = $true }
if ($NoBrowser) { $start.NoBrowser = $true }
if ($CheckOnly) { $start.CheckOnly = $true }
if ($Reload) { $start.Reload = $true }
& (Join-Path $PSScriptRoot 'start_windows.ps1') @start
exit $LASTEXITCODE
