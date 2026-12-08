<# Paramètres nommés transmis à start_postgresql_windows.ps1.
   Une table de hachage (splatting @parametres) lie chaque valeur à son paramètre :
   un tableau de chaînes transmettrait « -Port » comme une valeur et non comme un nom. #>

function Get-FramatexNetworkBaseUrl([string]$Ip, [int]$Port) {
  if ($Port -eq 443) { "https://$Ip" } else { "https://${Ip}:$Port" }
}

function New-FramatexNetworkLaunchParameters {
  param([int]$Port, [string]$PublicBaseUrl, [string]$TlsDir, [string]$LocalName = '',
        [string]$QrAddress = 'name', [switch]$NoBrowser)
  $parameters = @{
    Port = $Port
    Network = $true
    NetworkPublicBaseUrl = $PublicBaseUrl
    NetworkTlsDir = $TlsDir
    NetworkLocalName = $LocalName.ToLowerInvariant()
  }
  if ($QrAddress -eq 'name' -and $LocalName) { $parameters.NetworkQrLocalName = $true }
  if ($NoBrowser) { $parameters.NoBrowser = $true }
  $parameters
}

function New-FramatexMobileTestLaunchParameters {
  param([int]$Port, [string]$PublicBaseUrl, [switch]$NoBrowser)
  $parameters = @{
    Port = $Port
    Demo = $true
    MobileTest = $true
    MobileRuntimeHost = '0.0.0.0'
    MobilePublicBaseUrl = $PublicBaseUrl
  }
  if ($NoBrowser) { $parameters.NoBrowser = $true }
  $parameters
}
