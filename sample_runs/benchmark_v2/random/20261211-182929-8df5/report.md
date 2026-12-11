# Playtest run 20261211-182929-8df5

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (random policy)
- Steps: 1000, decisions: 67, tiles covered: 10
- Bugs found: 1 (0 reproduced by replay)

## 1. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 86, position [1.01, 11.08], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 85 recorded inputs
- Clip: `clips/softlock_main.gif`
