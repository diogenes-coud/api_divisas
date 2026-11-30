# =============================================================================
# api_divisas - Programación diaria en el Programador de tareas de Windows
#
# Ejecuta "python\pythonw.exe -s -B main.py --saltar-si-ok" (Python portable) todos los días cada 1 hora en dos franjas:
#   02:MM a 06:MM y 18:MM a 23:MM (MM = -Minuto, por defecto 03, desfasado
#   de api_blue que usa :00). SQL Server directo o por VPN (ver config.txt).
#   Si se mueve la carpeta, volver a registrar (la tarea guarda la ruta).
# Con --saltar-si-ok, una vez que una corrida termina sin errores para la
# fecha de ayer, las siguientes del mismo día terminan sin hacer nada.
# main.py procesa desde la última fecha en la base hasta ayer (config.txt),
# así que es seguro de repetir: si no hay nada nuevo, no hace cambios.
#
# Uso (desde la carpeta del proyecto, en PowerShell):
#   .\scripts\programar_tarea.ps1 -Registrar                 # solo con la sesión iniciada
#   .\scripts\programar_tarea.ps1 -Registrar -SinSesion      # aunque no haya sesión (PowerShell como administrador)
#   .\scripts\programar_tarea.ps1 -Registrar -Minuto 6       # otro minuto de inicio de las franjas
#   .\scripts\programar_tarea.ps1 -Estado
#   .\scripts\programar_tarea.ps1 -Quitar
# =============================================================================
param(
    [switch]$Registrar,
    [switch]$SinSesion,
    [switch]$Estado,
    [switch]$Quitar,
    [ValidateRange(0, 59)]
    [int]$Minuto = 3
)

$ErrorActionPreference = "Stop"
$Nombre = "api_divisas - Carga diaria de divisas XE"
# Si la carpeta está en una unidad virtual de "subst" (ej. E:\ => C:\Users\feder),
# se registra con la ruta real: la unidad subst solo existe dentro de la sesión
# del usuario y la tarea (sobre todo con -SinSesion) no la vería.
function Resolve-RutaReal([string]$Ruta) {
    for ($i = 0; $i -lt 5; $i++) {
        $unidad = $Ruta.Substring(0, 2).ToUpper()
        $destino = $null
        foreach ($linea in @(subst.exe)) {
            if ($linea -match '^([A-Za-z]:)\\: => (.+)$' -and $Matches[1].ToUpper() -eq $unidad) {
                $destino = $Matches[2].TrimEnd('\')
            }
        }
        if (-not $destino) { return $Ruta }
        $Ruta = $destino + $Ruta.Substring(2)
    }
    return $Ruta
}

$Raiz = Resolve-RutaReal (Split-Path -Parent $PSScriptRoot)
$Python = Join-Path $Raiz "python\pythonw.exe"   # Python portable del proyecto
$Log = Join-Path $Raiz "logs\divisas.log"

if (-not ($Registrar -or $Estado -or $Quitar)) {
    Write-Output "Indicar -Registrar, -Estado o -Quitar (opcional: -SinSesion, -Minuto N)."
    exit 1
}

if ($Registrar) {
    if (-not (Test-Path $Python)) { throw "No existe $Python. Ejecutar primero P1_armar_python_portable.bat." }
    if (-not (Test-Path (Join-Path $Raiz "main.py"))) { throw "No existe main.py en $Raiz" }

    # -s: ignora paquetes instalados en la PC; -B: no crea __pycache__.
    $accion = New-ScheduledTaskAction -Execute $Python -Argument "-s -B main.py --saltar-si-ok" -WorkingDirectory $Raiz

    # Dos franjas diarias, cada 1 hora:
    #   02:MM a 06:MM (5 ejecuciones) y 18:MM a 23:MM (6 ejecuciones).
    # Los 5 minutos extra aseguran que se incluya la última hora de cada franja.
    $mm = "{0:D2}" -f $Minuto
    $disparadores = foreach ($franja in @(@{ Inicio = "02:$mm"; Horas = 4 }, @{ Inicio = "18:$mm"; Horas = 5 })) {
        $d = New-ScheduledTaskTrigger -Daily -At $franja.Inicio
        $r = New-ScheduledTaskTrigger -Once -At $franja.Inicio `
            -RepetitionInterval (New-TimeSpan -Hours 1) `
            -RepetitionDuration (New-TimeSpan -Hours $franja.Horas -Minutes 5)
        $d.Repetition = $r.Repetition
        $d
    }

    $opciones = New-ScheduledTaskSettingsSet `
        -StartWhenAvailable `
        -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries

    $usuario = "$env:USERDOMAIN\$env:USERNAME"
    $tipo = if ($SinSesion) { "S4U" } else { "Interactive" }
    $principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType $tipo -RunLevel Limited

    Register-ScheduledTask -TaskName $Nombre -Action $accion -Trigger $disparadores `
        -Settings $opciones -Principal $principal -Force `
        -Description "api_divisas: carga de cotizaciones XE a SQL Server (cada hora de 02:$mm a 06:$mm y de 18:$mm a 23:$mm). Log en $Log" | Out-Null

    Write-Output "Tarea registrada: '$Nombre' (usuario $usuario, modo $tipo, minuto :$mm)."
    $Estado = $true
}

if ($Quitar) {
    if (Get-ScheduledTask -TaskName $Nombre -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $Nombre -Confirm:$false
        Write-Output "Tarea '$Nombre' eliminada."
    } else {
        Write-Output "La tarea '$Nombre' no existe."
    }
    exit 0
}

if ($Estado) {
    $tarea = Get-ScheduledTask -TaskName $Nombre -ErrorAction SilentlyContinue
    if (-not $tarea) { Write-Output "La tarea '$Nombre' no existe."; exit 1 }
    $info = $tarea | Get-ScheduledTaskInfo
    Write-Output ("Tarea           : {0} ({1})" -f $tarea.TaskName, $tarea.State)
    Write-Output ("Comando         : {0} {1}" -f $tarea.Actions[0].Execute, $tarea.Actions[0].Arguments)
    Write-Output ("Carpeta         : {0}" -f $tarea.Actions[0].WorkingDirectory)
    Write-Output ("Usuario / modo  : {0} / {1}" -f $tarea.Principal.UserId, $tarea.Principal.LogonType)
    foreach ($t in $tarea.Triggers) {
        Write-Output ("Horario         : diario desde {0:HH:mm}, cada {1} durante {2}" -f [datetime]$t.StartBoundary, $t.Repetition.Interval, $t.Repetition.Duration)
    }
    Write-Output ("Última / próxima: {0} / {1}" -f $info.LastRunTime, $info.NextRunTime)
    $codigo = $info.LastTaskResult
    $texto = switch ($codigo) {
        0 { "OK" }
        1 { "alguna fecha o insert con error, se reintenta - ver logs\divisas.log" }
        2 { "error general (base de datos / config?), se reintenta - ver logs\divisas.log" }
        267011 { "nunca se ejecutó" }
        267009 { "en ejecución" }
        default { "ERROR - ver logs\divisas.log" }
    }
    Write-Output ("Último resultado: {0} ({1})" -f $codigo, $texto)
}
