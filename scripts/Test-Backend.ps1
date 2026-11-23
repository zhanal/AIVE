$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$testRoot = Join-Path $projectRoot 'storage\test-runs'
New-Item -ItemType Directory -Path $testRoot -Force | Out-Null
$testDirectory = [IO.Path]::GetFullPath((Join-Path $testRoot (Get-Date -Format 'yyyyMMdd-HHmmss-fff')))
if (-not $testDirectory.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The temporary test directory must stay within this project.'
}
Push-Location (Join-Path $projectRoot 'backend')
try {
    & (Join-Path $projectRoot '.venv\Scripts\python.exe') -m pytest -q --basetemp $testDirectory
    exit $LASTEXITCODE
}
finally { Pop-Location }
