# Paw Sokoban (`examples/hard/paw_sokoban`)

A classic **Sokoban** puzzle game built in native **Macondo `.maco`** scripting, starring a crate-pushing cat. Compiles natively (AOT, no VM or P-code in ROM) for **Super Nintendo (`snes`)**, **Game Boy (`gb`)** and **Neo Geo Pocket Color (`ngpc`)**, and also runs on **desktop** using the exact same SNES tileset, sprites, 320x240 room and HUD panel.

## Classic Sokoban rules

- Move one tile per direction press. The cat walks on floor/target tiles and pushes **exactly one** crate if the cell behind it is free.
- Crates cannot be pulled, cannot be pushed into walls or into another crate, and the cat cannot walk through walls or crates.
- A crate on a paw target turns into a green completed crate.
- When every crate is on a target, the room clears automatically and the next room starts. After room 6 a victory screen appears.
- **Undo** reverts up to **16 moves** (walks and pushes, including push counters). **Restart** resets the current room immediately.
- Progress (`unlocked_level`) is saved with `save_var` / `restore_var`; the Level Select screen lets you replay any unlocked room.

## Controls

| Action | Desktop | SNES | Game Boy | NGPC |
| --- | --- | --- | --- | --- |
| Move / Push | Arrow keys or `WASD` | D-Pad | D-Pad | D-Pad / stick |
| Start / Confirm (menus) | `Enter` or `Space`/`Z` | Start or A | Start or A | Option or A |
| Undo last move (in game) | `X` | B | B | B |
| Restart room (in game) | `Enter` | Start | Start | Option |
| Back from Level Select | `X` | B | B | B |

> **Desktop note:** `X` is Macondo's `ESC` action key on keyboard layouts. The keyboard `Esc` key closes the desktop window, so use `X` to undo or go back. `WASD` and arrow keys both move; `Space` or `Z` are `FIRE`, `Enter` is `ENTER`.

## Desktop uses the same SNES resources

The desktop build declares the SNES files in `config/platform_assets.maco`:

- `assets/snes/sokoban_tiles.png` (4 tiles: void, floor, brick wall, paw target)
- `assets/snes/cat_*.png`, `crate_normal.png`, `crate_goal.png`, `dust_puff.png`
- Same 320x240 layout: 8x8 board at `(32, 48)` (map columns 2..9, rows 3..10) and right-hand HUD at `x=176`.

Because the desktop VM does not load static Tiled maps, desktop draws the same board at runtime with a scripted map (`map_create` + `map_set`) fed from the SNES tileset PNG with the same 1-based GIDs used by the GB/NGPC overlay (1 void, 2 floor, 3 wall, 4 target). The title/select background is the same empty SNES room. No separate desktop art is used.

## Hardware budgets

- **Entities:** `1 GameDirector + 1 CatActor + up to 6 CrateEntity` = **8 entities max** on GB/NGPC (exactly within the 8-entity budget; the invisible director handles state/input/text so the cat can be spawned last on top of crates). SNES adds up to 2 inner walls and up to 6 paw targets (well within 32); desktop uses map-based targets plus transient `DustPuff` effects built from the SNES `dust_puff.png` (4096-entity pool). On SNES, OAM lower index draws in front, so `CatActor`/`CrateEntity` are spawned before the `InnerWall`/`TargetMarker` sprites; low-level helper types are also compensated by +8 px for `MACO_TILED_SPRITE_Y_OFFSET` so every sprite sits pixel-aligned in its tile.
- **Static arrays:** **58 cells total** on every target (limit 64 on GB/NGPC): `board_rows[8]` (walls in bits 0..7, targets in bits 8..15), `crate_gx[6]`, `crate_gy[6]`, `crate_on_tgt[6]`, `undo_cat[16]`, `undo_box[16]`.
- **Graphics:** 16x16 sprites and 16x16 Tiled/overlay tiles (`8 * 16 = 128x128` px board). On GB/NGPC every 8x8 quadrant uses at most 3 opaque colours plus transparency.
- **Audio:** `.m8t` chiptune cues (`step`, `push`, `goal`, `undo`, `reset`, `clear`) and looping `theme.m8t`, converted to BRR on SNES and PSG tones on GB/NGPC/desktop.
- **Engine hygiene:** blueprint 0 is reserved by the engine as the platformer-player type. The never-spawned `PlatformGuard` entity claims slot 0, so built-in platformer physics never touches the Sokoban actors, and all `draw_text`/`draw_var` calls live directly in `GameDirector`'s `ON_UPDATE` (no accidental persistent HUD entries in helper functions).

## Levels (all 6 verified solvable with exact BFS optima)

| Level | Name | Crates | Optimal Moves | Optimal Pushes |
| --- | --- | ---: | ---: | ---: |
| 1 | Warm-Up | 2 | 6 | 3 |
| 2 | L-Corridor | 3 | 16 | 7 |
| 3 | Central Pillar | 3 | 22 | 7 |
| 4 | Twin Alcoves | 4 | 18 | 6 |
| 5 | Warehouse Hall | 5 | 15 | 8 |
| 6 | Grand Cat Chamber | 6 | 14 | 6 |

## Project structure

- `main.maco` — Globals, packed static arrays, blueprint-0 guard function, and `WORLD` setup.
- `config/platform_assets.maco` — Constants, layout/GID/text-grid macros, and conditional `ASSET` declarations for `snes`, `gb`, `ngpc`, and desktop (SNES assets).
- `data/levels_data.maco` — Six verified packed `8x8` rooms and crate tables.
- `gameplay/01_board_manager.maco` — Level loading, board drawing (`spawn` markers on SNES; `map_set` on GB/NGPC/desktop), crate queries, classic move rules, multi-step undo ring and level-clear unlock logic.
- `gameplay/02_cat_player.maco` — `GameDirector` (title/select/playing/clear/victory state machine, dynamic HUD/text, input) and `CatActor` (visual sprite).
- `gameplay/03_crate_box.maco` — `PlatformGuard`, `CrateEntity`, SNES board marker entities and desktop dust FX (same SNES `dust_puff.png`).
- `make_assets.py` — Pure stdlib Python generator for all PNGs, tilesets, Tiled JSON maps and `.m8t` audio files.

## Build and run

Run commands from the repository root.

```powershell
# Regenerate art/audio (optional, already generated)
python examples/hard/paw_sokoban/make_assets.py

# Desktop P-code (written beside the source; same SNES assets)
.\macoc.exe examples/hard/paw_sokoban/main.maco
.\macorun.exe examples/hard/paw_sokoban/main.pcode

# Desktop P-code in build/exports (run from repository root)
.\macoc.exe examples/hard/paw_sokoban/main.maco build/exports/paw_sokoban_desktop.pcode
.\macorun.exe build/exports/paw_sokoban_desktop.pcode

# Desktop embedded executable (P-code + resources packed inside, needs raylib.dll)
.\macoc.exe --port windows examples/hard/paw_sokoban/main.maco build/exports/paw_sokoban_desktop.exe
.\build\exports\paw_sokoban_desktop.exe

# Super Nintendo (SNES)
.\macoc.exe --port snes examples/hard/paw_sokoban/main.maco build/exports/paw_sokoban.sfc

# Game Boy (GB)
.\macoc.exe --port gb examples/hard/paw_sokoban/main.maco build/exports/paw_sokoban.gb

# Neo Geo Pocket Color (NGPC)
.\macoc.exe --port ngpc examples/hard/paw_sokoban/main.maco build/exports/paw_sokoban.ngc
```

Loose desktop P-code resolves the declared `examples/hard/paw_sokoban/assets/...` paths from the repository root; embedded desktop executables and console ROMs carry their resources internally.

## Validation

Checked end-to-end with the scripted 6-room solutions (plus undo, restart, back-to-title and level select):

- **Desktop:** full 6-room playthrough to the victory screen on `macorun` (loose P-code from the repository root); the embedded Windows `.exe` boots with embedded SNES resources; multi-step undo, restart and `X` back from Level Select verified. Desktop visuals use the SNES tileset/sprites.
- **SNES:** full 6-room playthrough to `YOU WIN!` in snes9x libretro, including aligned target/wall/crate sprites, undo, restart and Level Select.
- **Game Boy:** full 6-room playthrough to `YOU WIN!` in gambatte libretro, including HUD, aligned board, undo and Level Select.
- **NGPC:** full 6-room playthrough to `YOU WIN!` in mednafen_ngp libretro, including all six goal crates visible, undo and Level Select.
