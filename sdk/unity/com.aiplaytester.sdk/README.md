# AI Playtester SDK for Unity

Lets the [AI Playtester](../../../README.md) agent play and test a Unity game over the
[playtester protocol v1](../../../docs/sdk/protocol.md). No ML-Agents, no scene changes: one interface and one call.

## Install

In your project's `Packages/manifest.json`, add a local path (or a git URL) to this folder:

```json
"com.aiplaytester.sdk": "file:../../sdk/unity/com.aiplaytester.sdk"
```

## Use

```csharp
using AiPlaytester;

public class MyGame : MonoBehaviour, IPlaytesterGame
{
    void Start() => PlaytesterHost.Attach(this);   // listens only when launched with -playtester-port (always in the Editor)
    // ... implement Actions, Teleports, Zones, ResetGame, BeginStep, WriteState, NavPath ...
    void OnDoorOpened(bool hadKey) => PlaytesterHost.Emit("door_opened", ("had_key", hadKey));
}
```

While an agent is connected, read `PlaytesterHost.AgentConnected` and take input from `BeginStep(action)` instead of
the keyboard. The host freezes time between requests (lockstep), runs each step at a fixed 1/30 s per frame, and
adds to every observation: a JPEG of the screen, the measured FPS, every error or exception in the Unity log, and the
events you emitted.

Run the agent against the Editor (Play mode) with `playtest --game3d connect`, or let it launch a build with
`playtest --game3d path/to/Game.exe`.

The reference implementation is the Glitch City test game in `unity3d/Assets/City/Scripts/CityGame.cs`.
