# Playtest run 20261211-183525-e0f5

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (rl policy)
- Steps: 1000, decisions: 98, tiles covered: 132
- Bugs found: 3 (0 reproduced by replay)

## 1. [low] Frame rate dropped to 22 FPS

- Type: performance (detected by rule)
- Found at step 93, position [26.36, 10.3], area `particle_garden`
- Reproduced by input replay: not verified
- Repro: reset, then replay 92 recorded inputs
- Clip: `clips/performance_particle_garden.gif`

## 2. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 487, position [33.23, 11.05], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 190 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 3. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 560, position [12.73, 10.03], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 47 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`
