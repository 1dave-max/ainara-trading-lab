# Installs the phone notifier (ntfy) as a background task that starts when you log on.
. "$PSScriptRoot\_common.ps1"
New-Item -ItemType Directory -Force $NotifyDir | Out-Null
Copy-Item (Join-Path $PSScriptRoot '..\notifier\trade_notify.py') $NotifyDir -Force
$script = Join-Path $NotifyDir 'trade_notify.py'
$log    = Join-Path $NotifyDir 'notify.log'
& $Py $script --setup
Write-Host ""
Write-Host "Now subscribe to that topic in the ntfy app on your phone, then press Enter to send a test message." -ForegroundColor Yellow
Read-Host | Out-Null
& $Py $script --test
$action   = New-ScheduledTaskAction -Execute $PyW -Argument "`"$script`" --logfile `"$log`"" -WorkingDirectory $Ainara
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $NotifyTask -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Ainara trade notifier (Hyperliquid -> ntfy push, read-only)' -Force | Out-Null
Start-ScheduledTask -TaskName $NotifyTask
Write-Host "Notifier running. You should get 'Trade notifier started' on your phone within a minute. Log: $log" -ForegroundColor Green
