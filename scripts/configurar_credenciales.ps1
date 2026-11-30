# =============================================================================
# api_divisas - Credencial de SQL Server para el paquete portable
#
# Guarda usuario y clave en credenciales\sqlserver.xml con Export-Clixml
# (cifrado DPAPI: solo sirve para este usuario de Windows en esta PC).
# Si existe una credencial de la versión anterior (~\.api_divisas o ~\.api_so)
# ofrece copiarla, así no hay que volver a escribirla.
# =============================================================================
$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
$Carpeta = Join-Path $Raiz "credenciales"
$Archivo = Join-Path $Carpeta "sqlserver.xml"

function Test-Credencial([string]$Ruta) {
    try { $c = Import-Clixml -LiteralPath $Ruta; return [bool]$c.UserName } catch { return $false }
}

if (Test-Path $Archivo) {
    if (Test-Credencial $Archivo) {
        $usuario = (Import-Clixml -LiteralPath $Archivo).UserName
        $r = Read-Host "Ya hay una credencial guardada (usuario $usuario). ¿Reemplazarla? (s/N)"
        if ($r -notmatch '^[sS]') { Write-Output "Se mantiene la credencial actual."; exit 0 }
    } else {
        Write-Output "La credencial guardada no se puede leer (es de otro usuario o de otra PC). Hay que cargarla de nuevo."
    }
}

New-Item -ItemType Directory -Force -Path $Carpeta | Out-Null

$anteriores = @(
    (Join-Path $env:USERPROFILE ".$(Split-Path -Leaf $Raiz)\credentials.xml"),
    (Join-Path $env:USERPROFILE ".api_so\credentials.xml")
) | Where-Object { (Test-Path $_) -and (Test-Credencial $_) }

if ($anteriores -and -not (Test-Path $Archivo)) {
    $origen = @($anteriores)[0]
    $usuario = (Import-Clixml -LiteralPath $origen).UserName
    $r = Read-Host "Se encontró la credencial de la versión anterior (usuario $usuario). ¿Usarla? (S/n)"
    if ($r -notmatch '^[nN]') {
        Copy-Item -LiteralPath $origen -Destination $Archivo -Force
        Write-Output "Credencial copiada a $Archivo"
        exit 0
    }
}

$usuario = Read-Host "Usuario de SQL Server"
if (-not $usuario) { Write-Output "No se ingresó usuario."; exit 1 }
$clave = Read-Host "Clave de SQL Server" -AsSecureString
New-Object System.Management.Automation.PSCredential($usuario, $clave) | Export-Clixml -LiteralPath $Archivo -Force
Write-Output "Credencial guardada en $Archivo (cifrada para $env:USERNAME en $env:COMPUTERNAME)."
exit 0
