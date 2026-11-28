$ErrorActionPreference = "Stop"
$targetDirectory = Join-Path $PSScriptRoot "..\data\audio"
New-Item -ItemType Directory -Force -Path $targetDirectory | Out-Null
Add-Type -AssemblyName System.Speech
$synthesizer = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice = $synthesizer.GetInstalledVoices() | Where-Object { $_.Enabled } | Select-Object -First 1
if (-not $voice) { throw "No enabled Windows speech synthesis voice is installed" }
$synthesizer.SelectVoice($voice.VoiceInfo.Name)
$synthesizer.SetOutputToWaveFile((Join-Path $targetDirectory "find_attention.wav"))
$synthesizer.Speak("Find my notes about attention mechanisms")
$synthesizer.Dispose()
