# Shared settings for the Trading Lab helper scripts. Edit $Ainara if Ainara is not in %USERPROFILE%\ainara.
$Ainara = Join-Path $HOME 'ainara'
$Py     = Join-Path $Ainara 'venv\Scripts\python.exe'
$PyW    = Join-Path $Ainara 'venv\Scripts\pythonw.exe'
if (-not (Test-Path $PyW)) { $PyW = $Py }
$Skills = Join-Path $Ainara 'ainara\my_skills'
$SchedTask  = 'Ainara Scheduler'
$NotifyTask = 'Ainara Trade Notifier'
$NotifyDir  = Join-Path $HOME 'trading-notify'
if (-not (Test-Path $Py)) { throw "Ainara's Python not found at $Py. Edit `$Ainara in windows\_common.ps1." }
