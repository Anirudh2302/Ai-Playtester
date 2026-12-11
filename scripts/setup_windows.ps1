# One-time Python setup on Windows (run from the repo folder in PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
$ErrorActionPreference = "Stop"
$conda = "$env:USERPROFILE\anaconda3\Scripts\conda.exe"
if (-not (Test-Path $conda)) { $conda = "conda" }
& $conda create -n playtester python=3.10 -y
& $conda run -n playtester python -m pip install --upgrade pip
& $conda run -n playtester python -m pip install -e ".[unity,dev]"
& $conda run -n playtester python -m pytest -q
Write-Host ""
Write-Host "Done. From now on, start with:  conda activate playtester" -ForegroundColor Green
