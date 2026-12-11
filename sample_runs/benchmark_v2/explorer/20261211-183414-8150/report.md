# Playtest run 20261211-183414-8150

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (explorer policy)
- Steps: 1000, decisions: 78, tiles covered: 60
- Bugs found: 2 (0 reproduced by replay)

## 1. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 29, position [9.97, 17.25], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 28 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 91, position [7.8, 11.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 61 recorded inputs
- Clip: `clips/softlock_main.gif`
