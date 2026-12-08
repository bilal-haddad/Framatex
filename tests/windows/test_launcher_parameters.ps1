<# Transmission des parametres des lanceurs vers start_postgresql_windows.ps1 (Windows).
   Les vrais lanceurs sont executes dans un dossier temporaire jusqu'a l'appel final :
   reseau, Python et certificat sont simules ; start_postgresql_windows.ps1 est remplace
   par un script portant EXACTEMENT son bloc param() qui enregistre les valeurs recues.
   Rien n'est demarre, aucun certificat n'est importe, aucun .env n'est lu. #>
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$scripts = Join-Path $repo 'scripts'
$failures = New-Object System.Collections.Generic.List[string]
function Check([string]$name, [bool]$ok, $detail = '') {
  if ($ok) { Write-Host "OK   $name" } else { Write-Host "FAIL $name $detail"; $failures.Add($name) }
}

# --- Simulations (les fonctions sont prioritaires sur les cmdlets du meme nom) ---
function Get-NetConnectionProfile { [CmdletBinding()] param() [pscustomobject]@{ NetworkCategory = 'Private'; InterfaceIndex = 7 } }
function Get-NetIPConfiguration { [CmdletBinding()] param()
  [pscustomobject]@{ InterfaceIndex = 7; InterfaceAlias = 'Wi-Fi'; IPv4DefaultGateway = '172.20.10.1'
    NetAdapter = [pscustomobject]@{ Status = 'Up' }; IPv4Address = @([pscustomobject]@{ IPAddress = '172.20.10.2' }) } }
function Get-NetIPInterface { [CmdletBinding()] param($InterfaceIndex, $AddressFamily) [pscustomobject]@{ InterfaceMetric = 25 } }
function Invoke-FakePython {
  $global:FakePythonArgs = @($args)
  $global:LASTEXITCODE = 0
  [pscustomobject]@{ ca_created = $false; ca_der = 'C:\certificats\framatex-ca.cer'
    ca_sha1 = $global:FakeCaThumbprint; ca_sha256 = '00' } | ConvertTo-Json -Compress
}

$sandbox = Join-Path ([IO.Path]::GetTempPath()) ('framatex-launchers-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $sandbox | Out-Null
$capture = Join-Path $sandbox 'capture.json'
try {
  foreach ($f in 'start_network_windows.ps1', 'start_mobile_test.ps1', 'launcher_parameters.ps1') {
    Copy-Item (Join-Path $scripts $f) $sandbox
  }
  Set-Content -LiteralPath (Join-Path $sandbox 'postgresql_windows_common.ps1') -Encoding UTF8 -Value "function Get-FramatexPython { 'Invoke-FakePython' }"
  $ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $scripts 'start_postgresql_windows.ps1'), [ref]$null, [ref]$null)
  $stubBody = @'
$bound = @{}
foreach ($key in $PSBoundParameters.Keys) {
  $value = $PSBoundParameters[$key]
  if ($value -is [System.Management.Automation.SwitchParameter]) { $value = $value.IsPresent }
  $bound[$key] = $value
}
$bound['PortType'] = $Port.GetType().Name
$bound | ConvertTo-Json | Set-Content -LiteralPath $env:FRAMATEX_LAUNCH_CAPTURE -Encoding UTF8
exit 0
'@
  $stub = Join-Path $sandbox 'start_postgresql_windows.ps1'
  Set-Content -LiteralPath $stub -Encoding UTF8 -Value ($ast.ParamBlock.Extent.Text + "`r`n" + $stubBody)
  $env:FRAMATEX_LAUNCH_CAPTURE = $capture
  $trusted = Get-ChildItem Cert:\CurrentUser\Root | Select-Object -First 1
  Check 'magasin de certificats racine lisible' ($null -ne $trusted)

  function Invoke-Launcher([string]$file, [hashtable]$options) {
    Remove-Item -LiteralPath $capture -ErrorAction SilentlyContinue
    $global:LASTEXITCODE = 0
    & (Join-Path $sandbox $file) @options | Out-Host
    $code = $LASTEXITCODE
    $data = if (Test-Path -LiteralPath $capture) { Get-Content -LiteralPath $capture -Raw | ConvertFrom-Json } else { $null }
    [pscustomobject]@{ Code = $code; Data = $data }
  }
  $before = $env:FRAMATEX_PUBLIC_BASE_URL
  $tlsDir = Join-Path $env:LOCALAPPDATA 'FRAMATEX\certificats'

  # 1. Commande signalee : start_network_windows.cmd -TrustCertificate (port 443, nom lisible).
  $global:FakeCaThumbprint = $trusted.Thumbprint
  $r = Invoke-Launcher 'start_network_windows.ps1' @{ TrustCertificate = $true }
  $d = $r.Data
  Check 'reseau 443 : lancement transmis' ($r.Code -eq 0 -and $d) "code=$($r.Code)"
  Check 'reseau 443 : Port entier 443' ($d.Port -eq 443 -and $d.PortType -eq 'Int32') "$($d.Port) $($d.PortType)"
  Check 'reseau 443 : -Network' ($d.Network -eq $true)
  Check 'reseau 443 : adresse sans port' ($d.NetworkPublicBaseUrl -eq 'https://172.20.10.2') $d.NetworkPublicBaseUrl
  Check 'reseau 443 : dossier des certificats' ($d.NetworkTlsDir -eq $tlsDir) $d.NetworkTlsDir
  Check 'reseau 443 : nom lisible' ($d.NetworkLocalName -eq 'framatex') $d.NetworkLocalName
  Check 'reseau 443 : QR par nom' ($d.NetworkQrLocalName -eq $true)
  Check 'reseau 443 : navigateur non desactive' ($null -eq $d.NoBrowser)
  Check 'reseau 443 : aucun mode demo' ($null -eq $d.Demo -and $null -eq $d.MobileTest)
  $py = $global:FakePythonArgs -join ' '
  Check 'certificat : IP et dossier transmis' ($py -match '--ip 172\.20\.10\.2' -and $py -match '--name framatex' -and $global:FakePythonArgs -contains $tlsDir) $py

  # 2. Port, QR par adresse IP, sans navigateur, nom en majuscules.
  $r = Invoke-Launcher 'start_network_windows.ps1' @{ Port = 8443; QrAddress = 'ip'; NoBrowser = $true; LocalName = 'FramaTex'; TrustCertificate = $true }
  $d = $r.Data
  Check 'reseau 8443 : Port entier 8443' ($r.Code -eq 0 -and $d.Port -eq 8443 -and $d.PortType -eq 'Int32') "code=$($r.Code)"
  Check 'reseau 8443 : adresse avec port' ($d.NetworkPublicBaseUrl -eq 'https://172.20.10.2:8443') $d.NetworkPublicBaseUrl
  Check 'reseau 8443 : QR par IP' ($null -eq $d.NetworkQrLocalName)
  Check 'reseau 8443 : -NoBrowser' ($d.NoBrowser -eq $true)
  Check 'reseau 8443 : nom en minuscules' ($d.NetworkLocalName -eq 'framatex')

  # 3. Certificat non approuve sans -TrustCertificate : refus, rien n'est lance.
  $global:FakeCaThumbprint = 'CERTIFICAT-NON-APPROUVE'
  $r = Invoke-Launcher 'start_network_windows.ps1' @{}
  Check 'certificat non approuve : arret code 3 sans lancement' ($r.Code -eq 3 -and $null -eq $r.Data) "code=$($r.Code)"
  Check 'variables de session restaurees' ($env:FRAMATEX_PUBLIC_BASE_URL -eq $before)

  # 4. Recette mobile isolee (demonstration).
  $r = Invoke-Launcher 'start_mobile_test.ps1' @{ Demo = $true; Port = 8001; NoBrowser = $true }
  $d = $r.Data
  Check 'mobile : Port entier 8001' ($r.Code -eq 0 -and $d.Port -eq 8001 -and $d.PortType -eq 'Int32') "code=$($r.Code)"
  Check 'mobile : -Demo -MobileTest' ($d.Demo -eq $true -and $d.MobileTest -eq $true)
  Check 'mobile : hote et adresse' ($d.MobileRuntimeHost -eq '0.0.0.0' -and $d.MobilePublicBaseUrl -eq 'http://172.20.10.2:8001') $d.MobilePublicBaseUrl
  Check 'mobile : -NoBrowser' ($d.NoBrowser -eq $true)
  Check 'mobile : aucune option reseau HTTPS' ($null -eq $d.Network)
  $refused = $false
  try { Invoke-Launcher 'start_mobile_test.ps1' @{ Port = 8001 } | Out-Null } catch { $refused = $true }
  Check 'mobile sans -Demo : refuse' $refused

  # 5. Ancien mecanisme (tableau de chaines) : reproduit l'erreur signalee sous Windows PowerShell.
  $old = @('-Port', 443, '-Network')
  $oldError = ''
  try { & $stub @old | Out-Null } catch { $oldError = $_.Exception.Message }
  if ($PSVersionTable.PSEdition -eq 'Desktop') {
    Check 'ancien tableau : erreur reproduite' ($oldError -match 'Port') $oldError
  } else { Write-Host "INFO ancien tableau sous PowerShell $($PSVersionTable.PSVersion) : $oldError" }
} finally {
  Remove-Item Env:FRAMATEX_LAUNCH_CAPTURE -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath $sandbox -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host ("PowerShell {0} ({1}) : {2} echec(s)" -f $PSVersionTable.PSVersion, $PSVersionTable.PSEdition, $failures.Count)
if ($failures.Count) { exit 1 }
exit 0
