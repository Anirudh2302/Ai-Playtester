# Playtest run 20261211-201424-f3a4

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: ollama/qwen3-vl:4b-instruct
- Steps: 1000, decisions: 137, tiles covered: 138
- Bugs found: 19 (0 reproduced by replay)

## 1. [low] white textured block appears to be a placeholder or bug

- Type: visual (detected by llm)
- Found at step 1, position [1.1, 11.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 0 recorded inputs
- Clip: none

## 2. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 17, position [5.13, 9.74], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 16 recorded inputs
- Clip: `clips/visual_main_1-2.gif`

## 3. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 27, position [8.72, 8.61], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 26 recorded inputs
- Clip: `clips/visual_main_2-2.gif`

## 4. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 39, position [12.35, 10.18], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 38 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 5. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 42, position [13.55, 10.55], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 41 recorded inputs
- Clip: `clips/visual_sealed_room_3-2.gif`

## 6. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 51, position [16.18, 10.19], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 50 recorded inputs
- Clip: `clips/visual_sealed_room_4-2.gif`

## 7. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 109, position [16.18, 11.08], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 108 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 8. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 160, position [34.91, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 22 recorded inputs
- Clip: `clips/visual_main_8-2.gif`

## 9. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 165, position [36.11, 10.03], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 27 recorded inputs
- Clip: `clips/visual_main_9-2.gif`

## 10. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 186, position [41.24, 8.93], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint key, then replay 48 recorded inputs
- Clip: `clips/visual_main_10-2.gif`

## 11. [medium] Locked door opened without the key

- Type: logic (detected by rule)
- Found at step 233, position [39.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint door_right, then replay 2 recorded inputs
- Clip: `clips/logic_main_9-2.gif`

## 12. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 296, position [9.03, 16.23], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 13. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 335, position [32.7, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 6 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 14. [critical] Crash: NullReferenceException: KeyPickup.OnTriggerEnter2D: key already consumed

- Type: crash (detected by rule)
- Found at step 354, position [36.71, 10.84], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint cursed_coin, then replay 25 recorded inputs
- Clip: `clips/crash_main.gif`

## 15. [medium] Player is inside solid level geometry (clipping)

- Type: clipping (detected by rule)
- Found at step 616, position [22.1, 0.45], area `inside_geometry`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 19 recorded inputs
- Clip: `clips/clipping_inside_geometry_5-0.gif`

## 16. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 649, position [25.34, 3.6], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 52 recorded inputs
- Clip: `clips/visual_main_6-0.gif`

## 17. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 655, position [26.93, 6.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint moving_platform, then replay 58 recorded inputs
- Clip: `clips/visual_main_6-1.gif`

## 18. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 710, position [18.1, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 3 recorded inputs
- Clip: `clips/visual_main_4-2.gif`

## 19. [low] White block appears to be a placeholder texture

- Type: visual (detected by llm)
- Found at step 776, position [9.63, 7.64], area `main`
- Reproduced by input replay: not verified
- Repro: reset to checkpoint enemy, then replay 69 recorded inputs
- Clip: `clips/visual_main_2-1.gif`
