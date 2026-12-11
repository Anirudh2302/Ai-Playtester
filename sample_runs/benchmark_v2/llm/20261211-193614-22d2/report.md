# Playtest run 20261211-193614-22d2

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 157, tiles covered: 180
- Bugs found: 8 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 38, position [12.79, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 112, position [16.18, 11.08], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 111 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 3. [critical] Crash: NullReferenceException: KeyPickup.OnTriggerEnter2D: key already consumed

- Type: crash (detected by rule)
- Found at step 180, position [36.92, 10.2], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 29 recorded inputs
- Clip: `clips/crash_main.gif`

## 4. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 280, position [39.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 5. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 368, position [32.7, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 6 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 6. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 487, position [9.96, 17.34], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 32 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 7. [medium] Player is stuck and cannot move or jump

- Type: stuck (detected by rule)
- Found at step 578, position [21.1, 12.09], area `trap`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint trap, then replay 34 recorded inputs
- Clip: `clips/stuck_trap_5-3.gif`

## 8. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 616, position [22.1, 0.46], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 18 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`
