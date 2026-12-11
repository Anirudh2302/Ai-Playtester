# Playtest run 20261211-183748-7c76

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (rl policy)
- Steps: 1000, decisions: 87, tiles covered: 116
- Bugs found: 2 (0 reproduced by replay)

## 1. [low] Frame rate dropped to 22 FPS

- Type: performance (detected by rule)
- Found at step 93, position [26.36, 10.36], area `particle_garden`
- Reproduced by input replay: not verified
- Repro: reset, then replay 92 recorded inputs
- Clip: `clips/performance_particle_garden.gif`

## 2. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 195, position [12.73, 11.03], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 48 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`
