# Prints where Ainara keeps its config, Bureau plans and reports on THIS PC (needed for the install steps).
# Each line says NOT FOUND if the lab resolved a path that is not there, which is what to send back if the
# dashboard looks wrong.
. "$PSScriptRoot\_common.ps1"
Push-Location $Ainara
& $Py -c "import sys, pathlib; sys.path.insert(0, r'$Skills\crypto'); import tradinglab as t; c = t._config_dir(); rows = [('Config folder', c), ('Bureau plans', t._bureau_dir()), ('scheduler.yaml', c / 'scheduler.yaml'), ('Run reports', t._reports_dir()), ('Data folder', t.get_data_dir()), ('Trading log', t._trade_log_path()), ('User skills', r'$Skills')]; [print(f'{k:15}', pathlib.Path(v), '' if pathlib.Path(v).exists() else '   <-- NOT FOUND') for k, v in rows]"
Pop-Location
