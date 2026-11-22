$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot

Push-Location (Join-Path $projectRoot 'frontend')
try {
    # npm.cmd avoids the PowerShell execution-policy restriction on npm.ps1.
    & npm.cmd run dev
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
