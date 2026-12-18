$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

python -m py_compile "$Root\pronest_core.py" "$Root\pronest_pdf.py" "$Root\pronest_nc1_converter.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name Lyta `
    --icon "$Root\app.ico" `
    --add-data "$Root\app.ico;." `
    --distpath "$Root\dist" `
    --workpath "$Root\build" `
    --specpath "$Root\build" `
    --exclude-module tkinter `
    --exclude-module matplotlib `
    --exclude-module scipy `
    --exclude-module pandas `
    --exclude-module PyQt5 `
    --exclude-module PyQt6 `
    "$Root\pronest_nc1_converter.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build OK: $Root\dist\Lyta.exe"
