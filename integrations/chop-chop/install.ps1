# Adds the AI Playtester to a local copy of Chop Chop. The game's own files stay as they are, except one added line
# in Packages/manifest.json that points at the SDK.
#   .\integrations\chop-chop\install.ps1 -Game external\chop-chop
param([string]$Game = "external\chop-chop")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = (Resolve-Path (Join-Path $here "..\..")).Path
$project = (Resolve-Path (Join-Path $Game "UOP1_Project")).Path

$target = Join-Path $project "Assets\Playtester"
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item -Recurse -Force (Join-Path $here "Assets\Playtester\*") $target

$manifest = Join-Path $project "Packages\manifest.json"
$text = [IO.File]::ReadAllText($manifest)
if ($text -notmatch "com\.aiplaytester\.sdk") {
    $sdk = "file:" + ((Join-Path $repo "sdk\unity\com.aiplaytester.sdk") -replace "\\", "/")
    $text = [regex]::Replace($text, '("dependencies"\s*:\s*\{)', "`$1`n    `"com.aiplaytester.sdk`": `"$sdk`",", 1)
    [IO.File]::WriteAllText($manifest, $text)
}
Write-Host "Installed into $project"
