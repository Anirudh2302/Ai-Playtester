# Playtest run 20261211-012022-56c6

- Game: mock-glitch-garden (bug seed [1, 2, 3, 4, 5, 6, 8])
- Model: none (explorer only)
- Steps: 1500, decisions: 220, tiles covered: 54
- Bugs found: 5 (5 reproduced by replay)

## 1. [medium] Player entered an area that should be unreachable (collision gap)

- Type: clipping (detected by rule)
- Found at step 30, position [12.7, 10.0], area `sealed_room`
- Reproduced by input replay: yes
- Repro: reset, then replay 30 recorded inputs
- Clip: `clips/clipping_sealed_room_3-2.gif`

## 2. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 64, position [1.1, 11.1], area `main`
- Reproduced by input replay: yes
- Repro: reset, then replay 64 recorded inputs
- Clip: `clips/softlock_main.gif`

## 3. [high] Player stops responding to input after pausing

- Type: softlock (detected by rule)
- Found at step 90, position [15.1, 11.1], area `sealed_room`
- Reproduced by input replay: yes
- Repro: reset, then replay 90 recorded inputs
- Clip: `clips/softlock_sealed_room.gif`

## 4. [high] Player left the level bounds without dying

- Type: out_of_bounds (detected by rule)
- Found at step 171, position [9.5, 16.08], area `main`
- Reproduced by input replay: yes
- Repro: reset, then replay 171 recorded inputs
- Clip: `clips/out_of_bounds_main.gif`

## 5. [medium] Player is stuck and cannot move or jump

- Type: stuck (detected by rule)
- Found at step 814, position [2.7, 11.1], area `main`
- Reproduced by input replay: yes
- Repro: reset, then replay 814 recorded inputs
- Clip: `clips/stuck_main_0-2.gif`
