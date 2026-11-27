# Removes the background tasks (scheduler and notifier). Your files and settings are kept.
. "$PSScriptRoot\_common.ps1"
foreach ($t in $SchedTask, $NotifyTask) {
  if (Get-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $t -Confirm:$false
    Write-Host "Removed $t"
  }
}
Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Where-Object { $_.CommandLine -match 'scheduler\.py|ainara\.(orakle|bureau)\.server|trade_notify\.py' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
