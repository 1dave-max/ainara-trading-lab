# Shared settings for the Trading Lab helper scripts. Edit $Ainara if Ainara is not in %USERPROFILE%\ainara.
$Ainara = Join-Path $HOME 'ainara'
$Py     = Join-Path $Ainara 'venv\Scripts\python.exe'
$PyW    = Join-Path $Ainara 'venv\Scripts\pythonw.exe'
if (-not (Test-Path $PyW)) { $PyW = $Py }
# Ainara's user skills live in one of two places depending on how it was installed: a repo checkout
# nests them (ainara\ainara\my_skills), a plain install does not (ainara\my_skills). Use whichever
# exists rather than assuming, and fall back to the nested layout when neither is there yet.
$Skills = @((Join-Path $Ainara 'ainara\my_skills'), (Join-Path $Ainara 'my_skills')) |
          Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Skills) { $Skills = Join-Path $Ainara 'ainara\my_skills' }
$SchedTask  = 'Ainara Scheduler'
$NotifyTask = 'Ainara Trade Notifier'
$NotifyDir  = Join-Path $HOME 'trading-notify'
if (-not (Test-Path $Py)) { throw "Ainara's Python not found at $Py. Edit `$Ainara in windows\_common.ps1." }
