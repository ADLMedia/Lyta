$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

python -m compileall -q "$Root\lyta" "$Root\lyta_app.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m PyInstaller --noconfirm --clean --distpath "$Root\dist" --workpath "$Root\build" "$Root\lyta.spec"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Build OK: $Root\dist\Lyta.exe"
