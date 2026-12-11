# Playtest run 20261211-192752-c91a

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 143, tiles covered: 159
- Bugs found: 6 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 38, position [12.69, 10.03], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 108, position [16.18, 11.08], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 107 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 3. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 269, position [39.04, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 4. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 343, position [32.72, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 6 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 5. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 429, position [9.19, 17.28], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 37 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 6. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 541, position [22.1, 0.43], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 14 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`
