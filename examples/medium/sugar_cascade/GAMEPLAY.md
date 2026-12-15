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

There is no manual shuffle button. When a settled board has no valid move, the
game automatically plants a playable pair in cells 13/14/21 so the player is
never stuck.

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
- The high score is stored when the platform supports persistent variables.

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
- **NGPC / WonderSwan / Lynx:** their small viewports use a cursor-following
  sprite window (3×2 on NGPC) with a compact HUD.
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
`CELL_DX/DY`) so the Tiled frame and sprite cells always agree: 112,64 on the
320-wide native layout and 32,32 on GB-class screens. `VIEW_W` selects the HUD
layout (two compact rows below 176 pixels, one row above), and the small
viewports trade board cells for a readable cursor-following window instead of
dropping draws silently.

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
