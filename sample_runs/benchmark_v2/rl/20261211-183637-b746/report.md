# Playtest run 20261211-183637-b746

- Game: unity-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
- Model: none (rl policy)
- Steps: 1000, decisions: 112, tiles covered: 143
- Bugs found: 3 (0 reproduced by replay)

## 1. [low] Frame rate dropped to 22 FPS

- Type: performance (detected by rule)
- Found at step 94, position [26.08, 10.25], area `particle_garden`
- Reproduced by input replay: not verified
- Repro: reset, then replay 93 recorded inputs
- Clip: `clips/performance_particle_garden.gif`

## 2. [medium] Collected coin did not increase the coin counter

- Type: logic (detected by rule)
- Found at step 403, position [33.16, 11.04], area `main`
- Reproduced by input replay: not verified
- Repro: reset, then replay 118 recorded inputs
- Clip: `clips/logic_main_8-2.gif`

## 3. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 693, position [12.76, 10.21], area `sealed_room`
- Reproduced by input replay: not verified
- Repro: reset, then replay 111 recorded inputs
- Clip: `clips/clipping_sealed_room.gif`
