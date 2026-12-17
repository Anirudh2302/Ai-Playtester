# Unity setup (Windows)

The whole level, player, HUD and ML-Agents bridge are created from code at startup, so
there is no scene to build by hand.

## 1. Open the project
1. Unity Hub > **Add** > **Add project from disk** > select the repo's `unity` folder.
2. Open it with Unity 6.7 (6000.7.0f1), the version in `ProjectSettings/ProjectVersion.txt`. First import takes a
   few minutes while Unity downloads ML-Agents 4.2.0 and the other packages in `Packages/manifest.json`.
3. If the console shows errors about ML-Agents, open **Window > Package Manager**, press **+ >
   Install package by name** and enter `com.unity.ml-agents`.

## 2. Play it yourself
1. Open `Assets/Scenes/Main.unity` (it is in the repo; the level itself is built from code).
2. Press **Play**. Controls: A/D or arrows to move, Space to jump, E to interact, Esc or P to pause.
3. Set the Game view aspect to about **3:1** (e.g. 1320x440) so the whole level fits.
4. Seeded bugs are enabled in builds with the `-bugs 1,5` command-line argument, or by the playtester at runtime.

## 3. Make a Windows build for the agent
1. **File > Build Profiles** > Windows > add `Assets/Scenes/Main.unity` > **Build** into
   `Builds/Windows/` at the repo root, named `GlitchGarden.exe`.
2. Player settings: **Run In Background** on, **Fullscreen Mode** Windowed, 1320x440.

## 4. Run the playtester against the build
```powershell
conda create -n playtester python=3.10 -y
conda activate playtester
pip install -e ".[unity,dev]"
playtest --build Builds/Windows/GlitchGarden.exe --bugs 1,2,5,8 --steps 600
```
Ollama must be running with `qwen3-vl:4b-instruct` pulled. Add `--no-llm` for an explorer-only run.

## 5. Train the RL explorer (optional, GPU)
```powershell
pip install -e ".[train]"
mlagents-learn config/explorer_ppo.yaml --env=Builds/Windows/GlitchGarden.exe --run-id=explorer --env-args -nocamera -training
copy results\explorer\Playtester.onnx models\explorer.onnx
```
