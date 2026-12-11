# Train the RL explorer (PPO + curiosity) on the Windows build. Run from the repo folder:
#   powershell -ExecutionPolicy Bypass -File scripts\train_explorer.ps1
# Takes about 1-2 hours. Press Ctrl+C once to stop early (the model is still saved); run again to resume.
$ErrorActionPreference = "Continue"
function Fail($msg) { Write-Host "`nFAILED: $msg" -ForegroundColor Red; Write-Host "Send a screenshot of this window." -ForegroundColor Red; exit 1 }

$conda = "$env:USERPROFILE\anaconda3\Scripts\conda.exe"
if (-not (Test-Path $conda)) { $conda = "conda" }
$base = (& $conda info --base).Trim()
$envDir = Join-Path $base "envs\playtester"
$py = Join-Path $envDir "python.exe"
$learn = Join-Path $envDir "Scripts\mlagents-learn.exe"
if (-not (Test-Path $py)) { Fail "run scripts\setup_windows.ps1 first" }
if (-not (Test-Path "Builds\Windows\GlitchGarden.exe")) { Fail "build the game first (Playtester > Build Windows)" }

Write-Host "Checking the ML-Agents trainer install (PyTorch, ~1 GB the first time)..." -ForegroundColor Cyan
& $py -m pip install --timeout 120 --retries 10 -e ".[unity,train]"
if ($LASTEXITCODE -ne 0) { Fail "trainer install failed" }
& $py -c "import mlagents.trainers.learn, torch; print('trainer OK, torch', torch.__version__)"
if ($LASTEXITCODE -ne 0) { Fail "the trainer does not import" }

$extra = @()
if (Test-Path "results\explorer_v3\Playtester\checkpoint.pt") { $extra += "--resume" } else { $extra += "--force" }
Write-Host "Training... watch 'Mean Reward' go up. Progress also at http://localhost:6006 if you run tensorboard." -ForegroundColor Cyan
& $learn config/explorer_ppo.yaml --env=Builds/Windows/GlitchGarden.exe --run-id=explorer_v3 --num-envs=4 @extra --env-args -nocamera -training
if (-not (Test-Path "results\explorer_v3\Playtester.onnx")) { Fail "training did not produce results\explorer_v3\Playtester.onnx" }

New-Item -ItemType Directory -Force models | Out-Null
Copy-Item results\explorer_v3\Playtester.onnx models\explorer.onnx -Force
Copy-Item results\explorer_v3\Playtester.onnx unity\Assets\Playtester\Resources\explorer.onnx -Force
Write-Host "`nDone. Trained explorer saved to models\explorer.onnx" -ForegroundColor Green
