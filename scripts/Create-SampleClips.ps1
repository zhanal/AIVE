$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$localTools = Join-Path $projectRoot '.tools\ffmpeg'
$ffmpeg = $null
if (Test-Path -LiteralPath $localTools) {
    $ffmpeg = Get-ChildItem -LiteralPath $localTools -Filter ffmpeg.exe -Recurse |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $ffmpeg) {
    $installedFfmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($installedFfmpeg) { $ffmpeg = $installedFfmpeg.Source }
}
if (-not $ffmpeg) { throw 'Install FFmpeg first using scripts/Install-FFmpeg.ps1.' }

$sampleDirectory = Join-Path $projectRoot 'storage\samples'
New-Item -ItemType Directory -Path $sampleDirectory -Force | Out-Null
$sampleClips = @(
    @{ Name = '01-landscape.mp4'; Size = '1280x720'; Color = '0x065f46' },
    @{ Name = '02-portrait.mp4'; Size = '720x1280'; Color = '0x1e40af' },
    @{ Name = '03-square.mp4'; Size = '720x720'; Color = '0xc2410c' }
)
foreach ($clip in $sampleClips) {
    $destination = Join-Path $sampleDirectory $clip.Name
    if (Test-Path -LiteralPath $destination) {
        Write-Output ("Already exists, keeping: " + $clip.Name)
        continue
    }
    $filter = 'color=c={0}:s={1}:r=30' -f $clip.Color, $clip.Size
    & $ffmpeg -hide_banner -loglevel error -nostdin -n -f lavfi -i $filter -t 10 -an -c:v libx264 -preset veryfast -pix_fmt yuv420p -movflags +faststart $destination
    if ($LASTEXITCODE -ne 0) { throw ('Could not generate ' + $clip.Name) }
    Write-Output ('Created ' + $clip.Name)
}
Write-Output 'Three synthetic clips, ten seconds each, under storage/samples.'
$musicPath = Join-Path $sampleDirectory 'demo-music.wav'
if (-not (Test-Path -LiteralPath $musicPath)) {
    & $ffmpeg -hide_banner -loglevel error -nostdin -n -f lavfi -i 'sine=frequency=220:sample_rate=48000' -f lavfi -i 'sine=frequency=330:sample_rate=48000' -filter_complex 'amix=inputs=2:normalize=1,afade=t=in:d=0.5,afade=t=out:st=7:d=1' -t 8 $musicPath
    if ($LASTEXITCODE -ne 0) { throw 'Could not generate demo audio.' }
    Write-Output 'Created demo-music.wav (synthetic tones for mixing checks).'
}
