# Playtest run 20261211-202113-d36a

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 121, tiles covered: 117
- Bugs found: 13 (0 reproduced by replay)

## 1. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 33, position [10.0, 17.18], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 32 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 2. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 71, position [12.77, 10.02], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 3. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 143, position [16.18, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 109 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 4. [critical] Crash: NullReferenceException: KeyPickup.OnTriggerEnter2D: key already consumed

- Type: crash (detected by rule)
- Found at step 193, position [36.95, 10.17], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 29 recorded inputs
- Clip: `clips/crash_main.gif`

## 5. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 211, position [39.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 6. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 309, position [32.71, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 6 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 7. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 311, position [33.11, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 8 recorded inputs
- Clip: `clips/visual_main_8-2.gif`

## 8. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 321, position [36.32, 8.61], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 18 recorded inputs
- Clip: `clips/visual_main_9-2.gif`

## 9. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 419, position [1.1, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/visual_main_0-2.gif`

## 10. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 503, position [22.1, 0.54], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 17 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`

## 11. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 641, position [11.12, 10.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 49 recorded inputs
- Clip: `clips/visual_main_2-2.gif`

## 12. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 656, position [12.79, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 64 recorded inputs
- Clip: `clips/visual_sealed_room_3-2.gif`

## 13. [low] Purple checkerboard texture suggests a missing or placeholder sprite

- Type: visual (detected by llm)
- Found at step 706, position [12.32, 11.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 114 recorded inputs
- Clip: `clips/visual_main_3-2.gif`
