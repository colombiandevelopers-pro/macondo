# Sugar Cascade — gameplay

**Genre:** match-three puzzle (Candy Crush-style).
**New name:** Sugar Cascade. No copyrighted names, characters, maps or art are used.

## Objective

Swap adjacent candies to line up **three or more** of the same kind. Cleared
candies fall, new ones drop in and cascades raise the combo multiplier. Clear
every frosted jelly slot and reach the stage score target before the moves run
out. Clear both stages to finish the game.

## Controls

| Action | Keyboard | Consoles |
|---|---|---|
| Move cursor | Arrow keys | D-pad |
| Select / deselect candy | Space or A | Fire (A / 2) |
| Swap | Hold Fire + direction, or select then press a direction | Fire + D-pad |
| Start / retry | Enter | Start / Plus or A |

On ZX Spectrum 48K, use the keyboard matrix or a Kempston joystick: A/Q left,
D/P right, W/O up, S/M down, Space fire/select, Enter start/retry (QAOP-style
layout with W/O/S/M supported too).

There is no manual shuffle button. When a settled board has no valid move, the
game automatically plants a playable pair in cells 13/14/21 so the player is
never stuck. Every adjacent swap is tested, including matches completed from
either side, from above/below a pair, or by filling a one-candy gap, plus
Color Bombs and adjacent special pairs. The planted color preserves jellies
and specials, avoids creating an immediate match, and any post-fall or
post-plant match is always sent back through the scanner so no triple is left
unresolved on the board. Newly generated boards are re-rolled until they
contain no starting triples.

## Rules

- The board is **6 columns × 5 rows** with six candy kinds plus a Color Bomb
  (`candy = 7`).
- A swap is accepted only if it creates a match or activates a special combo;
  otherwise the two candies swap back and the move is not spent.
- Each cleared candy scores **15 × combo**. Clearing a frosted jelly slot adds
  **+30**. Creating a striped/wrapped/Color Bomb candy scores **40 × combo**
  (and clears the jelly under that cell, adding its +30).
- Each cascade step raises the combo, so a chain of three clears is worth
  45 × 1, then 45 × 2, and so on (45 is the base for a plain triple).
- Gravity compacts each column downward and refills it from the top.
- A level is cleared only when **all jelly is gone** and the score target is
  reached. Running out of moves first is a game over.
- Remaining moves award **40 bonus points each** when a stage is cleared.
- The high score is stored when the platform supports persistent variables,
  and is also updated when a run ends out of moves.
- Swapping a candy that completes a 4/5 match forges the special on the moved
  candy; cascades forge specials on the first cell of the line and never reuse
  stale swap coordinates from earlier moves.
- The HUD shows readable score/moves/jelly labels on wide screens (compact
  labels on 160-pixel consoles), plus the current target and either the level
  number or the last cascade combo multiplier.

## Special candies

The packed cell format is `mark * 1000 + jelly * 100 + special * 10 + candy`:

- **Striped-H** (`special = 1`): matching 4 vertically creates a row-clearing
  candy.
- **Striped-V** (`special = 2`): matching 4 horizontally creates a
  column-clearing candy.
- **Wrapped** (`special = 3`): created when a vertical match crosses an
  existing horizontal match; clears the surrounding 3×3 area.
- **Color Bomb** (`special = 4`, `candy = 7`): created by matching 5 or more.
  Swapping it with a normal candy clears every candy of that color; swapping
  two Color Bombs clears the whole board.
- Swapping any two special candies clears both. Detonated specials can trigger
  other specials and start another cascade.

## Two levels

| Level | Target | Moves | Board | Jelly slots |
|---|---|---|---|---|
| 1 | 600 | 20 | Sweetshop window, first board map | 6 (rows 1–2, columns 1–3) |
| 2 | 1400 (cumulative) | 22 | Chocolate parlour, second board map | 12 (rows 1–3, columns 1–4) |

Score carries into level 2, so its target is a cumulative total.

## Platform adaptation

- **Game Boy / GBC / SMS / GG / NES:** the board is drawn through the sparse map
  overlay. Each of the 30 cells is one patch (the overlay holds 32) and the
  candy metatiles come from the target's tileset.
- **NGPC / WonderSwan:** the full 6×5 board is drawn through the 30-patch map
  overlay using `assets/sweep_color.png` (opaque 3-colour tiles, so every
  slot keeps the dark confectionery background instead of the sky colour).
  NGPC keeps its compact two-row HUD and 2bpp per-tile palettes; WonderSwan
  uses the 4bpp 16-colour palette and wide 3-letter HUD labels. Both seed the
  PRNG when a stage starts so boards vary even on targets whose static RAM
  initializers are not preloaded.
- **ColecoVision / SG-1000 / MSX:** the TMS9918 port uses the full 6×5
  map-overlay board below the reserved 8-row text HUD area, with the 18-tile
  periodic `assets/sweep_tms.png` sheet (kept within the 256-pattern VDP
  limit) and bright single-colour `assets/tms/` silhouettes for cursor,
  selection, swap and pop effects. All active HUD text (score/moves/jelly,
  target/level/combo and stage messages) stays inside text rows 0–7 so it is
  refreshed cleanly every frame.
- **ZX Spectrum:** the 256x192 48K build uses the same 30-patch map-overlay
  board on a 256x192 layout (`BOARD_MAP_X/Y` 5/8, `BOARD_SX/SY` 80/80). Its
  36-tile single-ink `assets/sweep_zx.png` sheet keeps six bright candy colours
  on black paper and includes striped/wrapped variants, so special candies
  keep their colour in the map. Cursor and selection use solid masks rendered
  as inverse-video attribute blocks (bright paper + black silhouette), which
  highlights the cell without losing the candy colour or shape. Single-ink
  `assets/zx/` sprites cover swap and pop sprites, and the beeper uses a
  cycle-bounded loop so music does not stall gameplay.
- **Lynx:** keeps the cursor-following 3×2 sprite window because it does not
  use the map-overlay path.
- **PCE, GBA, Genesis, SNES:** the full 6×5 board is drawn as sprites over the
  Tiled board (`Genesis` selects one sprite per cell; the others overlay
  badges/pop effects).
- **Desktop:** the board is drawn over a scripted Tiled tilemap with the full
  HUD and the bundled TTF font.
- **Wii (and the native framebuffer ports):** the full 6×5 colour sprite board
  is drawn over the pre-rendered 320×240 Tiled board with overlays painted
  after the candies, so selection and cursor remain visible on jelly cells.
  Audio uses PCM WAV assets resampled to the target output rate.
- **Low-resource targets:** one shared `.m8t` effect and one music loop.

## UX scaling

The board uses per-layout geometry constants (`BOARD_MAP_X/Y`, `BOARD_SX/SY`,
`CELL_DX/DY`) so the Tiled frame, map cells and sprite cells always agree:
112,64 on the 320-wide native layout, 64,32 on WonderSwan, 32,40 on NGPC,
80,80 on the TMS9918 family and ZX Spectrum, and 32,32 on GB-class screens. `VIEW_W` selects
the HUD layout (compact single-letter labels below 176 pixels, 3-letter labels
from 200 pixels and full labels from 256 pixels). The TMS HUD is confined to
text rows 0–7, matching the VDP overlay's eight reserved HUD rows.

## Modules

| Module | Responsibility |
|---|---|
| `config/constants.maco` | IDs, board geometry, HUD, targets, text-window sizes |
| `config/board_state.maco` | 30 cell globals and all game state |
| `entities/board_workers.maco` | board setup, deadlock check, matching, popping, gravity/refill |
| `entities/controller.maco` | input/swap state machine, HUD and board rendering, messages |
| `entities/slots.maco` | reserves entity slot 0 |
| `flow/board.maco` | swap/clear helpers and desktop Tiled map setup |
| `flow/input.maco`, `flow/scenes.maco`, `entities/cursor.maco` | layout notes (logic lives in controller/workers) |

## Original resources

The candy shapes, frame, tiles, maps, `.m8t` scores and `.wav` companions are
generated by `make_assets.py` and are original work. No third-party art or
audio is used. The desktop font is the engine's bundled
`assets/fonts/default.ttf`.
