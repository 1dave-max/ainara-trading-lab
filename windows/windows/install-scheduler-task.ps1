# Runs Ainara's scheduler (Orakle + Bureau + scheduled plans: guardian, trading scans) in the background,
# starting automatically when you log on and restarting if it stops. Windows equivalent of the Linux service.
# Don't open Polaris on this PC while it runs (they share ports 8100/8010) - see README-WINDOWS.md.
. "$PSScriptRoot\_common.ps1"
$action   = New-ScheduledTaskAction -Execute $PyW -Argument '-u scripts\scheduler.py --quiet' -WorkingDirectory $Ainara
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $SchedTask -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Ainara Sentinel scheduler (Orakle + Bureau + scheduled plans)' -Force | Out-Null
Start-ScheduledTask -TaskName $SchedTask
Start-Sleep 20
$ok = Test-NetConnection 127.0.0.1 -Port 8010 -InformationLevel Quiet -WarningAction SilentlyContinue
Write-Host "Task '$SchedTask' installed and started. Bureau answering: $ok" -ForegroundColor Green
if (-not $ok) { Write-Host "Not up yet - give it another minute, then check again with: Test-NetConnection 127.0.0.1 -Port 8010" }
