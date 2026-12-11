# One-time Python setup for Windows (Anaconda). Run from the repo folder:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
# ML-Agents 1.1.0 only supports Python 3.10.1 - 3.10.12, so we pin 3.10.12.
$ErrorActionPreference = "Continue"  # we check $LASTEXITCODE after each step

function Fail($msg) { Write-Host "`nFAILED: $msg" -ForegroundColor Red; Write-Host "Send a screenshot of this window." -ForegroundColor Red; exit 1 }

$conda = "$env:USERPROFILE\anaconda3\Scripts\conda.exe"
if (-not (Test-Path $conda)) { $conda = "$env:USERPROFILE\miniconda3\Scripts\conda.exe" }
if (-not (Test-Path $conda)) { $conda = "conda" }

Write-Host "1/4 Creating a fresh 'playtester' environment with Python 3.10.12..." -ForegroundColor Cyan
& $conda env remove -n playtester -y 2>$null | Out-Null
& $conda create -n playtester python=3.10.12 pip -y
if ($LASTEXITCODE -ne 0) { Fail "could not create the conda environment" }

$base = (& $conda info --base).Trim()
$py = Join-Path $base "envs\playtester\python.exe"
if (-not (Test-Path $py)) { Fail "python.exe not found at $py" }
$ver = & $py -c "import platform; print(platform.python_version())"
Write-Host "   Python $ver at $py"

Write-Host "2/4 Upgrading pip..." -ForegroundColor Cyan
& $py -m pip install --upgrade "pip<25" "setuptools<70" wheel
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed" }

Write-Host "3/4 Installing the playtester package + Unity bridge (takes a few minutes)..." -ForegroundColor Cyan
& $py -m pip install -e ".[unity,dev]"
if ($LASTEXITCODE -ne 0) { Fail "package install failed" }

Write-Host "4/4 Running the tests..." -ForegroundColor Cyan
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { Fail "tests failed" }
& $py -c "import mlagents_envs; print('ML-Agents bridge OK')"
if ($LASTEXITCODE -ne 0) { Fail "mlagents_envs did not import" }

Write-Host "`nDone. From now on, start each session with:  conda activate playtester" -ForegroundColor Green
