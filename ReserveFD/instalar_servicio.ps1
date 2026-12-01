# Deja ReserveFD siempre abierto: arranca solo con Windows y se reinicia si falla.
param([switch]$Quitar)
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$nombre = "ReserveFD"
$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $esAdmin) {
    $extra = ""; if ($Quitar) { $extra = "-Quitar" }
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" $extra"
    exit
}
try {
    if ($Quitar) {
        Stop-ScheduledTask -TaskName $nombre -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
        Remove-NetFirewallRule -DisplayName $nombre -ErrorAction SilentlyContinue
        Write-Host "ReserveFD ya no arranca solo. Tus datos no se borraron." -ForegroundColor Green
        Read-Host "Pulsa Enter para cerrar"; exit
    }
    Write-Host "Preparando Python y las dependencias (la primera vez tarda un poco)..."
    & cmd.exe /c "`"$dir\iniciar_servidor.bat`" preparar"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo preparar Python. Instala Python 3.12 desde python.org y vuelve a intentar." }

    $accion = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$dir\iniciar_servidor.bat`"`"" -WorkingDirectory $dir
    if ($dir -like "$env:SystemDrive\Users\*") {
        $disparador = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
        $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
        $modo = "cada vez que inicies sesión (la carpeta está dentro de tu usuario; muévela a C:\Proyectos\ReserveFD para que arranque al encender la PC)"
    } else {
        $disparador = New-ScheduledTaskTrigger -AtStartup
        $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
        $modo = "al encender la PC, sin necesidad de iniciar sesión"
    }
    $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $nombre -Action $accion -Trigger $disparador -Principal $principal -Settings $config -Force | Out-Null
    New-NetFirewallRule -DisplayName $nombre -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Private -ErrorAction SilentlyContinue | Out-Null
    Start-ScheduledTask -TaskName $nombre
    Start-Sleep -Seconds 6
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } | Select-Object -First 1).IPAddress
    Write-Host ""
    Write-Host "Listo. ReserveFD arrancará $modo." -ForegroundColor Green
    Write-Host "En esta PC:        http://127.0.0.1:5000"
    Write-Host "En la red del hotel: http://${ip}:5000"
    Write-Host "Si no abre, revisa el archivo servidor.log en esta carpeta."
} catch {
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "Pulsa Enter para cerrar"
