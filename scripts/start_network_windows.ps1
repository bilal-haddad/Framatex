<# FRAMATEX — accès depuis l'ordinateur ET le téléphone sur un Wi-Fi privé de confiance, en MODE NORMAL.
   Facultatif et désactivé par défaut : il faut lancer ce script. Base PostgreSQL, comptes, documents, Gemini,
   Gmail, FAQ, OCR : configuration normale, inchangée. Le fichier .env n'est jamais modifié.
   - HTTPS obligatoire, avec un certificat gratuit créé sur ce poste (autorité « FRAMATEX Réseau privé »).
   - Refus de démarrer tant que ce PC ne fait pas confiance au certificat (-TrustCertificate l'installe pour
     le compte Windows courant, avec confirmation de Windows ; aucun droit administrateur).
   - Adresse lisible https://framatex.local (port 443 s'il est libre, sinon le suivant), repli sur l'IP.
   - PostgreSQL reste en écoute locale uniquement. Ctrl+C ferme l'accès réseau.

     scripts\start_network_windows.cmd -TrustCertificate     (première fois)
     scripts\start_network_windows.cmd                       (ensuite)
     scripts\start_network_windows.cmd -QrAddress ip         (QR sur l'adresse IP, pour Android)
#>
[CmdletBinding()]
param([ValidateRange(1,65535)][int]$Port = 443,
      [ValidatePattern('^$|^[A-Za-z0-9]([A-Za-z0-9-]{0,38}[A-Za-z0-9])?$')][string]$LocalName = 'framatex',
      [ValidateSet('name','ip')][string]$QrAddress = 'name',
      [switch]$TrustCertificate, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'postgresql_windows_common.ps1')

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

$TlsDir = Join-Path $env:LOCALAPPDATA 'FRAMATEX\certificats'
$python = Get-FramatexPython
$nameForCert = if ($LocalName) { $LocalName.ToLowerInvariant() } else { 'framatex' }
$json = & $python (Join-Path $PSScriptRoot 'local_tls.py') ensure --dir $TlsDir --name $nameForCert --ip $ip
if ($LASTEXITCODE -ne 0) { throw 'Le certificat HTTPS n''a pas pu être préparé.' }
$tls = $json | ConvertFrom-Json
if ($tls.ca_created) { Write-Host "Nouvelle autorité de certification FRAMATEX créée : $($tls.ca_der)" -ForegroundColor Cyan }

# Ce PC doit faire confiance au certificat AVANT que des données réelles soient servies en réseau.
$trusted = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Thumbprint -eq $tls.ca_sha1 }
if (-not $trusted) {
  if (-not $TrustCertificate) {
    Write-Host 'Ce PC ne fait pas encore confiance au certificat FRAMATEX. Relancez avec -TrustCertificate.' -ForegroundColor Yellow
    exit 3
  }
  Write-Host 'Windows va demander de confirmer l''installation du certificat « FRAMATEX Réseau privé » : répondez Oui.' -ForegroundColor Yellow
  Import-Certificate -FilePath $tls.ca_der -CertStoreLocation Cert:\CurrentUser\Root | Out-Null
  if (-not (Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Thumbprint -eq $tls.ca_sha1 })) {
    throw 'Certificat non approuvé sur ce PC : accès réseau non démarré.'
  }
}

$ipBase = if ($Port -eq 443) { "https://$ip" } else { "https://${ip}:$Port" }
$saved = @{}
foreach($name in 'FRAMATEX_RUNTIME_HOST','FRAMATEX_PUBLIC_BASE_URL','FRAMATEX_TLS_CERT','FRAMATEX_TLS_KEY','FRAMATEX_TLS_CA','FRAMATEX_COOKIE_SECURE','FRAMATEX_LOCAL_NAME','FRAMATEX_QR_LOCAL_NAME') {
  $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process')
}
try {
  Write-Host "ACCÈS RÉSEAU PRIVÉ : $($selected.InterfaceAlias) ($ip). Certificat à installer sur l'iPhone : $($tls.ca_der)" -ForegroundColor Cyan
  Write-Host "Empreinte SHA-256 du certificat : $($tls.ca_sha256)" -ForegroundColor DarkCyan
  Write-Host 'Si Windows le demande, autorisez Python uniquement sur Réseaux privés. Refusez Réseaux publics.' -ForegroundColor Yellow
  $args = @('-Port',$Port,'-Network','-NetworkPublicBaseUrl',$ipBase,'-NetworkTlsDir',$TlsDir,'-NetworkLocalName',$LocalName.ToLowerInvariant())
  if ($QrAddress -eq 'name' -and $LocalName) { $args += '-NetworkQrLocalName' }
  if ($NoBrowser) { $args += '-NoBrowser' }
  & (Join-Path $PSScriptRoot 'start_postgresql_windows.ps1') @args
  exit $LASTEXITCODE
} finally {
  foreach($name in $saved.Keys) {
    if ($null -eq $saved[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
    else { Set-Item "Env:$name" $saved[$name] }
  }
}
