$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'Python environment is missing. Run python -m venv .venv, then .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt from the project root.'
}

Push-Location (Join-Path $projectRoot 'backend')
try {
    & $projectPython -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
