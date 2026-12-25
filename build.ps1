$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

python -m compileall -q "$Root\lyta" "$Root\lyta_app.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name Lyta `
    --icon "$Root\assets\app.ico" `
    --add-data "$Root\assets\app.ico;assets" `
    --add-data "$Root\assets\tekla;assets\tekla" `
    --collect-submodules lyta `
    --distpath "$Root\dist" `
    --workpath "$Root\build" `
    --specpath "$Root\build" `
    --exclude-module tkinter `
    --exclude-module matplotlib `
    --exclude-module scipy `
    --exclude-module pandas `
    --exclude-module PyQt5 `
    --exclude-module PyQt6 `
    "$Root\lyta_app.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build OK: $Root\dist\Lyta.exe"
