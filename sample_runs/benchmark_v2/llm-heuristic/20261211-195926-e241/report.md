# Playtest run 20261211-195926-e241

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 121, tiles covered: 117
- Bugs found: 9 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 36, position [12.33, 11.07], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 35 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 113, position [16.18, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 112 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 3. [critical] Crash: NullReferenceException: KeyPickup.OnTriggerEnter2D: key already consumed

- Type: crash (detected by rule)
- Found at step 149, position [35.71, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 11 recorded inputs
- Clip: `clips/crash_main.gif`

## 4. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 178, position [39.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 5. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 283, position [32.69, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 5 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 6. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 360, position [9.96, 17.27], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 34 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 7. [medium] Player is stuck and cannot move or jump

- Type: stuck (detected by rule)
- Found at step 452, position [21.1, 12.08], area `trap`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint trap, then replay 36 recorded inputs
- Clip: `clips/stuck_trap_5-3.gif`

## 8. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 503, position [22.1, 0.54], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 30 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`

## 9. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 681, position [1.9, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 77 recorded inputs
- Clip: `clips/softlock_main.gif`
