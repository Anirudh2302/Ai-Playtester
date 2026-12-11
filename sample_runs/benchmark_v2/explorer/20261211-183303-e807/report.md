# Playtest run 20261211-183303-e807

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (explorer policy)
- Steps: 1000, decisions: 92, tiles covered: 71
- Bugs found: 4 (0 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 38, position [12.68, 11.08], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 37 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`

## 2. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 89, position [8.02, 17.3], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 88 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 3. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 315, position [14.26, 11.09], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 119 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 4. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 700, position [1.02, 11.09], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 84 recorded inputs
- Clip: `clips/softlock_main.gif`
