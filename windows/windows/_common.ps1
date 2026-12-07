# Shared settings for the Trading Lab helper scripts. Edit $Ainara if Ainara is not in %USERPROFILE%\ainara.
$Ainara = Join-Path $HOME 'ainara'
# The virtual environment is '.venv' in some Ainara installs and 'venv' in others. Use whichever
# actually holds a Python, and fall back to 'venv' so the error at the end names a sensible path.
$Venv = @((Join-Path $Ainara '.venv'), (Join-Path $Ainara 'venv')) |
        Where-Object { Test-Path (Join-Path $_ 'Scripts\python.exe') } | Select-Object -First 1
if (-not $Venv) { $Venv = Join-Path $Ainara 'venv' }
$Py     = Join-Path $Venv 'Scripts\python.exe'
$PyW    = Join-Path $Venv 'Scripts\pythonw.exe'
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
if (-not (Test-Path $Py)) { throw "Ainara's Python not found. Looked for Scripts\python.exe under '.venv' and 'venv' in $Ainara. Edit `$Ainara in windows\_common.ps1." }
