$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$missingTools = 0

foreach ($toolName in @('git', 'node', 'npm.cmd')) {
    if (Get-Command $toolName -ErrorAction SilentlyContinue) {
        & $toolName --version
        if ($LASTEXITCODE -ne 0) { $missingTools++ }
    }
    else {
        Write-Output "MISSING: $toolName"
        $missingTools++
    }
}

if (Test-Path -LiteralPath $projectPython) {
    # Sending code through stdin also works with Windows PowerShell 5.1 quoting.
    @'
import sys
import sqlite3
from importlib.metadata import version
print("Python:", sys.version.split()[0])
print("SQLite:", sqlite3.sqlite_version)
print("FastAPI:", version("fastapi"))
print("Uvicorn:", version("uvicorn"))
'@ | & $projectPython -
    if ($LASTEXITCODE -ne 0) { $missingTools++ }
}
else {
    Write-Output 'MISSING: project Python environment (.venv)'
    $missingTools++
}

$localTools = Join-Path $projectRoot '.tools\ffmpeg'
foreach ($mediaTool in @('ffmpeg', 'ffprobe')) {
    $mediaBinary = $null
    if (Test-Path -LiteralPath $localTools) {
        $mediaBinary = Get-ChildItem -LiteralPath $localTools -Filter "$mediaTool.exe" -Recurse |
            Select-Object -First 1 -ExpandProperty FullName
    }
    if (-not $mediaBinary) {
        $mediaCommand = Get-Command $mediaTool -ErrorAction SilentlyContinue
        if ($mediaCommand) { $mediaBinary = $mediaCommand.Source }
    }
    if ($mediaBinary) {
        $mediaVersionOutput = & $mediaBinary -version
        $mediaExitCode = $LASTEXITCODE
        $mediaVersionOutput | Select-Object -First 1
        if ($mediaExitCode -ne 0) { $missingTools++ }
    }
    else {
        Write-Output "MISSING: $mediaTool. Run scripts/Install-FFmpeg.ps1."
        $missingTools++
    }
}

$nextPackage = Join-Path $projectRoot 'frontend\node_modules\next\package.json'
if (Test-Path -LiteralPath $nextPackage) {
    Write-Output ('Next.js: ' + (Get-Content -LiteralPath $nextPackage -Raw | ConvertFrom-Json).version)
}
else {
    Write-Output 'MISSING: frontend dependencies. Run npm.cmd ci in frontend/.'
    $missingTools++
}

if ($missingTools -gt 0) {
    throw "$missingTools setup check(s) failed. Install the missing tools listed above and run this command again."
}
Write-Output 'Setup checks passed. Run Test-Backend.ps1 and the browser workflow to verify behavior.'
