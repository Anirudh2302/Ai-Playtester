# Playtester protocol v1

The agent talks to a game through one small protocol, so the same agent can test any engine. A game (or an engine
plugin) runs a **server**; the agent is the **client**. Unity support ships as a drop-in package
(`sdk/unity/com.aiplaytester.sdk`); anything else that can open a TCP socket and write JSON can implement it.

## Transport

- TCP on `127.0.0.1`, port `7777` by default (game flag `-playtester-port N`).
- One JSON object per line (UTF-8, `\n`-terminated), in both directions. One request in flight at a time.
- Request: `{"id": 7, "cmd": "step", "args": {...}}`
- Reply: `{"id": 7, "ok": true, "result": {...}}` or `{"id": 7, "ok": false, "error": "message"}`

## Lockstep time

While a client is connected the game is **paused between requests**. `step` applies an action, lets the game run for
`frames` rendered frames (default 4), captures the screen, pauses again and replies. Wall-clock speed therefore
never changes what the agent sees, and a slow model cannot make the game run ahead of it.

If the game pauses itself (Unity: `Time.timeScale = 0`), that pause is kept between steps. A game that loads areas
asynchronously finishes loading before `reset` replies, and a `step` that leaves an area replies once the next one is
up (Unity: implement `IPlaytesterLoading`).

## Commands

| Command | Args | Result |
| --- | --- | --- |
| `hello` | `{"client": "ai-playtester", "protocol": 1}` | `{"protocol": 1, "game", "engine", "actions": [names], "teleports": [names], "zones": [names], "bugs": [ids], "frame": {"w", "h"}}` |
| `reset` | `{"checkpoint": name or null, "seed": int}` | an observation |
| `step` | `{"action": name, "frames": int}` | an observation |
| `set_bugs` | `{"ids": [int]}` | `{}` (seeded-bug flags, for benchmarking only) |
| `nav_path` | `{"to": [x, y, z]}` or `{"to": "teleport name"}` | `{"reachable": bool, "points": [[x, y, z], ...]}` from the engine's navmesh |
| `quit` | `{}` | `{}`, then the server closes the connection |

Unknown commands reply `ok: false`; a client must not treat that as a crash.

## Observation

```json
{"step": 412,
 "frame": "<base64 JPEG>",
 "state": {
   "x": 12.5, "y": 0.0, "z": -40.2, "yaw": 90.0, "vel": [0.0, -0.1, 4.8], "grounded": true,
   "zone": "market", "inside_geometry": false, "bounds": {"min": [-200, -20, -200], "max": [200, 120, 200]},
   "fps": 58.2, "frame_ms": 17.1, "deaths": 0, "crashed": false, "level_complete": false,
   "events": [{"type": "door_opened"}], "errors": ["NullReferenceException: ..."]
 }}
```

Required state keys: `x y z yaw grounded zone events errors fps`. Optional keys the 3D oracles use: `vel` (m/s),
`inside_geometry` (the player is inside a mesh that should be solid), `bounds` (leaving it = out of the world),
`contacts` (`[{"name": "fence", "visible": false}]`: colliders the player pushed against this step, and whether
anything is drawn there), `deaths`, `dead` (the player is dead and waiting to respawn, so standing still is expected),
`paused`. Coordinates are engine units (metres in Unity),
`y` up. `events` and `errors` hold only what happened during this step. Games may add any other keys; the agent
passes them to the model as debug state.

## Actions (3D third-person)

`noop`, `forward`, `back`, `left`, `right` (strafe), `turn_left`, `turn_right` (45 degrees per step), `jump`,
`forward_jump`, `sprint`, `interact`, `pause`. A game lists the actions it supports in `hello`.
