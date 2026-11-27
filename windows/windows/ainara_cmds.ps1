# Short commands for PowerShell. Load them in every new window with:
#   Add-Content $PROFILE ". '<full path to>\windows\ainara_cmds.ps1'"
# then open a new PowerShell window and type e.g.  ainara-status
. "$PSScriptRoot\_common.ps1"
function Stop-AinaraProcs { Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Where-Object { $_.CommandLine -match 'scheduler\.py|ainara\.(orakle|bureau)\.server' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force } }
function ainara-start   { Start-ScheduledTask -TaskName $SchedTask }
function ainara-stop    { Stop-ScheduledTask -TaskName $SchedTask; Stop-AinaraProcs }
function ainara-restart { ainara-stop; Start-Sleep 3; ainara-start }
function ainara-status  { "Task: " + (Get-ScheduledTask -TaskName $SchedTask).State; "Orakle :8100 " + (Test-NetConnection 127.0.0.1 -Port 8100 -InformationLevel Quiet -WarningAction SilentlyContinue); "Bureau :8010 " + (Test-NetConnection 127.0.0.1 -Port 8010 -InformationLevel Quiet -WarningAction SilentlyContinue) }
function ainara-full    { Push-Location $Ainara; & $Py (Join-Path $Skills 'crypto\tradinglab.py') --status; Pop-Location }
function ainara-guard   { Invoke-RestMethod -Method Post http://127.0.0.1:8010/v1/conductor/plans/guardian_only/run }
function ainara-lab     { Start-Process (Join-Path $Skills '_components\CryptoTradinglab\index.html') }
function ainara-notify-test { & $Py (Join-Path $NotifyDir 'trade_notify.py') --test }
function ainara-notify-log  { Get-Content (Join-Path $NotifyDir 'notify.log') -Tail 20 }
