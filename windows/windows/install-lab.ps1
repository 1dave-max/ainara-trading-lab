# Copies the lab skill and its card into Ainara's user skills folder.
. "$PSScriptRoot\_common.ps1"
$src = Join-Path $PSScriptRoot '..\my_skills'
New-Item -ItemType Directory -Force (Join-Path $Skills 'crypto'), (Join-Path $Skills '_components\CryptoTradinglab') | Out-Null
Copy-Item (Join-Path $src 'crypto\tradinglab.py'), (Join-Path $src 'crypto\tradinglab.SKILL.md') (Join-Path $Skills 'crypto') -Force
Copy-Item (Join-Path $src '_components\CryptoTradinglab\index.html') (Join-Path $Skills '_components\CryptoTradinglab') -Force
Write-Host "Lab installed in $Skills. Restart Ainara (or the scheduler task) so it loads." -ForegroundColor Green

# The Ataria Trading dashboard (radar, market mood, scans, results): a page that reads Ainara on this PC.
$Dash = Join-Path $HOME 'Ataria Dashboard'
New-Item -ItemType Directory -Force $Dash | Out-Null
Copy-Item (Join-Path $PSScriptRoot '..\dashboard\*') $Dash -Force
try {
  $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ataria Trading.lnk'))
  $lnk.TargetPath = Join-Path $Dash 'index.html'
  $lnk.IconLocation = (Join-Path $Dash 'ataria.ico') + ',0'
  $lnk.Description = 'Ataria Trading dashboard (needs Polaris or the Ainara scheduler running)'
  $lnk.Save()
  Write-Host "Dashboard installed in $Dash, with an 'Ataria Trading' shortcut on your desktop." -ForegroundColor Green
} catch {
  Write-Host "Dashboard installed in $Dash. Open index.html there in your browser." -ForegroundColor Green
}
