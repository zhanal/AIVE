$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$projectRoot = Split-Path -Parent $PSScriptRoot
$toolsDirectory = Join-Path $projectRoot '.tools'
$extractDirectory = Join-Path $toolsDirectory 'ffmpeg'
$archivePath = Join-Path $toolsDirectory 'ffmpeg-release-essentials.zip'
$downloadUrl = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
# The published digest of the 9.1 Windows essentials release asset.
$expectedHash = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'

New-Item -ItemType Directory -Path $toolsDirectory -Force | Out-Null
if (Test-Path -LiteralPath $extractDirectory) {
    $existingBinary = Get-ChildItem -LiteralPath $extractDirectory -Filter ffmpeg.exe -Recurse |
        Select-Object -First 1
    $existingProbe = Get-ChildItem -LiteralPath $extractDirectory -Filter ffprobe.exe -Recurse |
        Select-Object -First 1
    if ($existingBinary -and $existingProbe) {
        Write-Output 'FFmpeg and ffprobe are already installed for this project.'
        $existingVersion = & $existingBinary.FullName -version
        $existingVersion | Select-Object -First 1
        exit 0
    }
}

Write-Output 'Downloading FFmpeg 9.1 Windows essentials from the official Gyan build mirror...'
if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
    # Native curl is faster for large files on Windows and can resume a download.
    & curl.exe --fail --location --silent --show-error --connect-timeout 20 --max-time 600 --continue-at - --output $archivePath $downloadUrl
    if ($LASTEXITCODE -ne 0) { throw 'FFmpeg download failed. Rerun this script to resume it.' }
}
else {
    Invoke-WebRequest -Uri $downloadUrl -OutFile $archivePath -UseBasicParsing -TimeoutSec 600
}
$actualHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash
if ($actualHash -ne $expectedHash) {
    throw 'FFmpeg checksum mismatch. The archive was not extracted.'
}

Expand-Archive -LiteralPath $archivePath -DestinationPath $extractDirectory -Force
$binary = Get-ChildItem -LiteralPath $extractDirectory -Filter ffmpeg.exe -Recurse |
    Select-Object -First 1
if (-not $binary) {
    throw 'The extracted archive did not contain ffmpeg.exe.'
}
$probe = Join-Path $binary.DirectoryName 'ffprobe.exe'
if (-not (Test-Path -LiteralPath $probe)) {
    throw 'The extracted archive did not contain ffprobe.exe.'
}
$ffmpegVersion = & $binary.FullName -version
if ($LASTEXITCODE -ne 0) { throw 'FFmpeg could not start.' }
$ffmpegVersion | Select-Object -First 1
$ffprobeVersion = & $probe -version
if ($LASTEXITCODE -ne 0) { throw 'ffprobe could not start.' }
$ffprobeVersion | Select-Object -First 1
Write-Output 'Installed under .tools/ffmpeg. Your system PATH was not modified.'
