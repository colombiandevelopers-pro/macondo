# Bubble Pop Neo (`examples/hard/bubble_pop_neo`)

Original arcade puzzle game inspired by **Bust-a-Move / Puzzle Bobble (Neo Geo)** with **5 progressive levels**, starring an animated gunner cat (**`CatGunner`**). Written in native **Macondo `.maco`** scripting (AOT compiled - no VM or P-code in ROM) for **Game Boy (`gb`)**, **Super Nintendo (`snes`)**, **Neo Geo Pocket Color (`ngpc`)**, **Game Boy Advance (`gba`)**, **Sega Genesis / Mega Drive (`genesis`)**, **PlayStation (`ps1`)**, and **Desktop** (which reuses the exact SNES sprites, tiles, and arena backdrop).

## Controls

| Action | Desktop | GB / NGPC / GBA | SNES | Genesis | PS1 |
| --- | --- | --- | --- | --- | --- |
| Rotate Cannon (`-72°` to `+72°`) | `LEFT` / `RIGHT` (or `A` / `D`) | D-Pad | D-Pad | D-Pad | D-Pad |
| Center Cannon straight up | `UP` (or `W`) | D-Pad Up | D-Pad Up | D-Pad Up | D-Pad Up |
| Fire Bubble | `SPACE` (or `Z`) | `A` | `A` | `A` | Cross (`X`) |
| Start / Retry / Continue | `SPACE` or `ENTER` | `A` / `Start` | `A` / `Start` | `A` / `Start` | Cross / `Start` |

### Gameplay Rules (Bust-a-Move style)

- **Hexagonal board:** 8×8 logical hex grid (odd rows have 7 cells and are shifted half a tile / 8 px right) for authentic Neo Geo honeycomb packing.
- **Fair color picker:** `CurrentBubble` and `NextBubble` are always chosen from colors that still exist on the board; extinct colors are re-rolled automatically after every pop/avalanche.
- **Aiming guide:** a dotted trajectory preview that bounces off side walls (up to 8 dots on Desktop/PS1, 4 dots on SNES/Genesis, single aim dot on GB/NGPC/GBA).
- **Circle collision & anchored snap:** the fired bubble uses fixed-point (`x16`) center physics, elastic wall bounces, circle-to-circle collision, and snaps to the nearest **empty anchored** hex cell (row 0 or adjacent to an existing bubble). It never overwrites occupied cells or leaves unattached bubbles.
- **Match-3+ & avalanches:** connect 3 or more equal bubbles to pop them; any bubbles no longer connected to the ceiling fall away. Score: `10` per popped bubble and `20 × 2^(n-1)` per avalanche (capped at 8 dropped bubbles for 16-bit safety). High score uses `save_var(high_score)` / `restore_var(high_score)` (Desktop, GBA SRAM and PS1 memory card persist it; Genesis keeps it in RAM for the session).
- **Ceiling drop:** the ceiling lowers one row after `drop_interval - (level_colors - colors_present)` landed shots (minimum 2). As in Puzzle Bobble, clearing colors makes the ceiling drop sooner! The `DROP x/y` HUD counter shows the current interval.
- **HURRY countdown & auto-fire:** after 10 seconds (`600` frames) without firing, `CatGunner` panics and the HUD shows `HURRY! 5..4..3..2..1` during the final 5 seconds; at zero the bubble fires automatically.
- **Deadline / win / lose:** bubbles crossing the glowing deadline line trigger `GAME OVER`; clearing every bubble triggers `CLEAR!` and advances to the next round (5 rounds total, then `VICTORY!`).

## `CatGunner` Animation States

| State | Trigger |
| --- | --- |
| `CAT_IDLE` | Blinking & tail wag while waiting |
| `CAT_CRANKING` | Alternating paw crank frames while aiming left/right |
| `CAT_SHOOT` | Pulling the cannon lever (12 frames on shot) |
| `CAT_CHEER` | Happy jump celebration on Match-3+ pops & avalanches |
| `CAT_PANIC` | Bristled fur during `HURRY!` or when bubbles are one row from the deadline |
| `CAT_DEFEAT` | Sad/dizzy pose on game over |
| `CAT_VICTORY` | Victory dance on level clear & final ending |

## The 5 Progressive Levels

| Level | Name | Colors / Patterns | Ceiling Drop | Formation |
| --- | --- | --- | --- | --- |
| 1 | Emerald Forest | 3 (Plain, Striped, Dot) | Every 7 shots | Symmetric easy arch |
| 2 | Crystal Cavern | 4 (+ Ring) | Every 6 shots | Inverted pyramid (wall bounces) |
| 3 | Sunset Temple | 4 | Every 6 shots | Hanging pillars (big avalanches) |
| 4 | Clockwork Tower | 5 (+ Star) | Every 5 shots | Closed diamond with inner cores |
| 5 | Starlight Core | 5 | Every 4 shots | Dense finale core |

## Rendering & Hardware Budgets

- **Entities:** 8 entity types total (`NullActor` sentinel, `CatGunner`, `BubbleLauncher`, `CurrentBubble`, `NextBubble`, `FallingBubble`, `FlyingBubble`, plus `AimDot` on GB/NGPC/GBA only). `reserve_entity_ids()` (never called) forces `NullActor` to be type 0 and is never spawned, so no active type-0 entity ever triggers the native runtime's legacy platformer physics/camera scroll hack when falling bubbles or FX appear - the background stays fixed during avalanches on every native port.
  - **GB / NGPC / GBA:** max 8 simultaneous active entities (`CatGunner` + `BubbleLauncher` + `CurrentBubble` + `NextBubble` + `AimDot` + `FlyingBubble` or up to 3 `FallingBubble` FX).
  - **Genesis:** max 6 active entities (4 core actors + `FlyingBubble` or up to 2 `FallingBubble` FX); board bubbles, ceiling beam and 4 guide dots are submitted with `draw_sprite()` and stay below the runtime's 80-sprite cap.
  - **SNES / PS1 / Desktop:** up to 8 active entities (4 core actors + up to 4 `FallingBubble` FX); board bubbles, ceiling beam and guide dots are submitted with `draw_sprite()`.
- **Static arrays (56 cells on GB/NGPC/GBA, within the 64-cell budget):**
  - `grid_l[8]` + `grid_r[8]` - bit-packed `8×8` hex grid (3 bits/cell, 4 cells/int on GB/NGPC/GBA; SNES/Genesis/PS1/Desktop mirror into a fast `cells[64]` + `occ_mask[8]` cache).
  - `vis_row[8]` - `8×8` visited bitmask.
  - `bfs_q[32]` - packed 64-entry iterative BFS queue (zero recursion, max 8 nested calls).
  - SNES/Genesis/PS1/Desktop also use `guide_pos[20]` (148 total array cells, well inside their 1024/4096-cell budgets).
- **Variable budget:** 64 static variables/arrays total on SNES/Genesis/PS1/Desktop (58 on GB/GBA), respecting the 64-variable engine limit.
- **Graphics:**
  - **SNES:** unscaled 256×224 Tiled arena from `assets/maps/arena_snes.json` + 23 tiles; baked static HUD labels (`ROUND /5 HIGH SCORE DROP /`) in the panel tiles keep per-frame `draw_var` calls to 5 (plus the `HURRY!` countdown). Descending ceiling bar is drawn as a single text line. **FASTROM** is enabled in `src/ports/snes_native/Makefile` so the full board renders at 60 fps.
  - **Desktop:** uses the exact same SNES sprites plus `assets/snes/arena_bg.png`, a 320×240 backdrop pre-rendered from the same SNES arena tiles/map/labels. No Tiled asset is declared on Desktop, avoiding the desktop runtime's static-map limitation and working both with loose resources (`macorun.exe main.pcode`) and a standalone embedded-resource executable.
  - **GB / NGPC:** 2bpp tileset expanded to 46 tiles (10 base tiles + 36 half-shift combos) for true hex-offset background tile rendering via `map_set()`; every 8×8 quadrant respects the strict 2bpp (`≤ 3` opaque colors + transparency) budget.
  - **GBA:** 16-color NGPC-style 4bpp sprites and 10-tile 40×15 arena map (`assets/maps/arena_gba.json`, visible metatile rows 6..14 at screen y 16..159); the free top 16 px is a 30×20 BG1 text HUD, while board bubbles, ceiling beam and guide dots use OAM sprites in 240×160 screen coordinates.
  - **Genesis:** 16-color 4bpp sprites and 10-tile 40×15 arena map (`assets/maps/arena_genesis.json`, BG_A scrolled down 16 px so rows 1..14 fill the 320×224 screen). HUD labels/values are drawn with the native text layer; board bubbles, ceiling beam and 4 guide dots use sprites.
  - **PS1:** native 320×240 framebuffer reusing `assets/maps/arena_snes.json` (top-left 320×240 of the 40×15 map), the SNES 23-tile arena with baked HUD labels, and SNES 16×16 sprites; 8 guide dots are drawn per frame.
- **Audio:** `.m8t` chiptune cues (`shoot`, `bounce`, `pop`, `avalanche`, `cat_cheer`, `ceiling`, `clear`, `gameover`) and looping `theme.m8t` for tone ports. GBA/Genesis expose one hardware SFX slot, so all SFX IDs alias the single declared cue. PS1 declares generated PCM WAV companions (`assets/audio/*.wav`) converted to SPU ADPCM.

## Project Structure

- `main.maco` - Entry point, globals, fixed-size arrays, and `WORLD` setup.
- `config/platform_assets.maco` - Constants, arena/UI geometry per platform, guide limits, and conditional `#if` asset declarations for `gb`, `snes`, `ngpc`, `gba`, `genesis`, `ps1`, and Desktop.
- `data/levels_data.maco` - Packed `8×8` hexagonal matrices for all 5 levels.
- `gameplay/01_hex_grid.maco` - Bit-packed grid / fast cell cache, coordinate packing for SNES virtual 320×240 ↔ 256×224, board & dotted/single-dot guide rendering, GB/NGPC combo-tile map overlay, board status, fair color picker.
- `gameplay/02_match_and_drop.maco` - Iterative BFS Match-3+ / avalanche logic, anchored snap search, circle collision, shot finish (ceiling drop, HURRY/fair colors/clear/game over).
- `gameplay/03_cat_and_launcher.maco` - `CatGunner` state machine & HUD/title screens, `BubbleLauncher` aiming + hurry/auto-fire, `CurrentBubble`, `NextBubble`.
- `gameplay/04_flying_bubble.maco` - Fixed-point `x16` trajectory, wall bounce, collision, snap placement, and resolution trigger.
- `gameplay/05_falling_fx.maco` - `FallingBubble` pop/gravity FX and GB/NGPC/GBA `AimDot` entity.
- `make_assets.py` - Pure Python stdlib generator for all PNG sprites, tilesets (GB/NGPC 36 combo tiles, SNES baked-label tiles, GBA/Genesis 16-color art), Tiled JSON maps, `assets/snes/arena_bg.png`, `.m8t` audio, and PCM `.wav` companions for PS1.

## Build Commands

```powershell
# Optional: regenerate all graphics, maps, backdrop, .m8t and .wav audio
python examples/hard/bubble_pop_neo/make_assets.py

# Desktop (P-code + loose SNES resources beside the P-code, or embedded .exe)
.\macoc.exe examples/hard/bubble_pop_neo/main.maco examples/hard/bubble_pop_neo/main.pcode
.\macorun.exe examples/hard/bubble_pop_neo/main.pcode

python tools/build_port.py windows examples/hard/bubble_pop_neo/main.maco examples/hard/bubble_pop_neo/main.pcode build/exports/bubble_pop_neo_desktop.exe

# Super Nintendo (SNES, FASTROM)
.\macoc.exe --port snes examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo.sfc

# Game Boy (GB)
.\macoc.exe --port gb examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo.gb

# Neo Geo Pocket Color (NGPC)
.\macoc.exe --port ngpc examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo.ngc

# Game Boy Advance (GBA)
.\macoc.exe --port gba examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo.gba

# Sega Genesis / Mega Drive
.\macoc.exe --port genesis examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo_genesis.bin

# PlayStation (PS1): writes .cue plus companion .bin
.\macoc.exe --port ps1 examples/hard/bubble_pop_neo/main.maco build/exports/bubble_pop_neo_ps1.cue
```

Each console command invokes `tools/build_port.py`; the equivalent explicit driver form is `python tools/build_port.py <port> <source.maco> <input.pcode> <output>`. GBA requires devkitARM + libtonc + `gbafix`, Genesis requires SGDK + Java 11+, and PS1 requires PSn00bSDK + CMake + Ninja (plus Java only when a TTF/OTF font is declared). Keep the generated `.bin` beside the PS1 `.cue`.
