$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$sampleDirectory = Join-Path $projectRoot 'storage\samples'
New-Item -ItemType Directory -Force -Path $sampleDirectory | Out-Null
$destination = Join-Path $sampleDirectory 'demo-narration.wav'
if (Test-Path -LiteralPath $destination) {
    Write-Output "Already exists, keeping: $destination"
    exit 0
}
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*' } | Select-Object -First 1
    if (-not $voice) { throw 'Install a Windows English speech voice or import your own narration recording.' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.SetOutputToWaveFile($destination)
    $speaker.Speak('Welcome to our video studio. We turn simple clips into a complete story. Add your voice, choose your music, and share something worth watching.')
    Write-Output "Created a synthetic English narration fixture: $destination"
}
finally { $speaker.Dispose() }
