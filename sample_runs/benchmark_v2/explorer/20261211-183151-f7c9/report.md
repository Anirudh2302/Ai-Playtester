# Playtest run 20261211-183151-f7c9

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (explorer policy)
- Steps: 1000, decisions: 79, tiles covered: 51
- Bugs found: 4 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 33, position [12.84, 10.19], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 32 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 85, position [16.18, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 84 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 3. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 176, position [7.25, 17.29], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 90 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 4. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 222, position [1.01, 11.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 45 recorded inputs
- Clip: `clips/softlock_main.gif`
