# Prints where Ainara keeps its config, Bureau plans and reports on THIS PC (needed for the install steps).
. "$PSScriptRoot\_common.ps1"
Push-Location $Ainara
& $Py -c "import sys; sys.path.insert(0, r'$Skills\crypto'); import tradinglab as t; c=t._config_dir(); print('Config folder :', c); print('Bureau plans  :', t._bureau_dir()); print('scheduler.yaml:', c / 'scheduler.yaml'); print('Run reports   :', t._reports_dir()); print('Data folder   :', t.get_data_dir()); print('User skills   :', r'$Skills')"
Pop-Location
