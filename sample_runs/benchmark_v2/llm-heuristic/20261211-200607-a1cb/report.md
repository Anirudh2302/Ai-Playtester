# Playtest run 20261211-200607-a1cb

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 114, tiles covered: 119
- Bugs found: 7 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 36, position [12.77, 10.03], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 35 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 108, position [16.18, 11.08], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 107 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 3. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 255, position [39.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 4. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 320, position [32.31, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 5 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 5. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 383, position [9.95, 17.23], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 35 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 6. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 503, position [22.1, 0.52], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 8 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`

## 7. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 733, position [6.12, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 88 recorded inputs
- Clip: `clips/softlock_main.gif`
