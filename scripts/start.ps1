param([int]$Port = 8001)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$PythonExe = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $PythonExe)) { throw 'Run py -3.11 -m venv .venv and install requirements-lock.txt first.' }
& $PythonExe scripts/start.py --port $Port
exit $LASTEXITCODE
