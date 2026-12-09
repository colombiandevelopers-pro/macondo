# Echoes of Alder

Original top-down village-and-caves adventure for the Macondo native console
ports. See [GAMEPLAY.md](GAMEPLAY.md) for the quest, controls, collision model and
platform adaptations.

## Build

```powershell
python examples/medium/echoes_of_alder/make_assets.py

.\macoc.exe examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.pcode

.\macoc.exe --port gb      examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.gb
.\macoc.exe --port nes     examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.nes
.\macoc.exe --port gbc     examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.gbc
.\macoc.exe --port sms     examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.sms
.\macoc.exe --port gg      examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.gg
.\macoc.exe --port pce     examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.pce
.\macoc.exe --port gba     examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.gba
.\macoc.exe --port genesis examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.bin
.\macoc.exe --port snes    examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.sfc
.\macoc.exe --port ngpc    examples/medium/echoes_of_alder/main.maco build/exports/echoes_of_alder.ngc
```

The NES export uses the MMC3 code-banked profile with two Tiled maps. The
desktop build uses generated script maps and a tile sheet; no Tiled JSON is
needed at runtime.

## Resource selection

| Target group | Art | Maps / collision | Audio |
|---|---|---|---|
| GB | `assets/gb/*.bmp`, `assets/gb/alder_tiles.png` | two GB Tiled maps | `.m8t` |
| GBC | `assets/gbc/*.bmp`, colour tiles | two Tiled maps, solid query | `.m8t` |
| NGPC | `assets/gbc/*.bmp`, colour tiles | two Tiled maps, solid query | `.m8t` |
| NES | colour sprites/tiles | village + interior Tiled maps, solid query | `.m8t` |
| SMS, GG, PCE, GBA, Genesis | colour sprites/tiles | two Tiled maps, solid query | `.m8t` |
| SNES | colour sprites, `assets/snes_tiles.png` | two SNES Tiled maps, rectangle collision fallback | `.m8t` → BRR |
| Desktop / PS1 / Dreamcast / N64 / Saturn | colour sprites | generated script maps, solid query | `.wav` |

The `#if` branches remove the unused maps, tilesets, `.m8t` or `.wav` assets from
each build. The desktop branch does not package Tiled maps; the console branches
do not package `config/script_maps.maco`.

## Constants and modules

`config/constants.maco` contains:

- sprite IDs `SPR_HERO_DOWN` … `SPR_HUD_DOT` (10–34),
- tile/map IDs `TILE_ALDER` 40, `MAP_VILLAGE` 41 and `MAP_INTERIOR` 42,
- audio IDs 50–54 / music 60,
- screen metrics, door coordinates, HUD positions and dialogue rows.

Gameplay modules: `flow/scenes.maco`, `entities/player.maco`,
`entities/npcs.maco`, `entities/enemies.maco`, `entities/items.maco` and
`entities/controller.maco`. Types 0/1/2 are the camera anchor and reserved
slots; real actors start at type 3.

## Motor capabilities added for this example

- **Desktop script-map tiles:** `load_resource(tile, ID)` now loads the declared
  tile sheet, and `hal_draw_tilemap` draws script-map cells from it. Top-down
  desktop games no longer render as abstract colour blocks.
- **NES banked collision:** `plat_solid` now enters the map bank and restores the
  R7 event bank after reading the solid table. Without this, the first collision
  check from a banked event made the rest of the event run from the map bank and
  the hero could not move.
- **NES text placement:** generated text literals are placed in the fixed
  `RODATA` window, freeing the pinned R6 code/data bank for banked events.
- **Expression spawns:** `spawn(Type, x, y)` accepts globals and integer
  expressions, not just literals. The hero, villagers and items now spawn at
  their intended coordinates on every target.
- **`draw_var`:** desktop now renders only the variable value, matching the
  native console HUD (`SCORE 120`, not `score: 120`).
- **Read-only solid query:** `map_solid_at` works on native AOT ports that have a
  Tiled map but no writable script map.

The SNES keeps the rectangle fallback because its hand-written core does not
define `maco_map_solid_at`. The desktop build uses the same rectangle checks to
keep its generated script map compact.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled; village, HUD, title and house screenshots checked |
| NES | MMC3 code-banked ROM; movement, collision, HUD, house door checked in Mesen |
| GB | native ROM with the 3-colour-per-8×8 mono sprite set |
| GBC | native ROM with the `assets/gbc` outline-free sprite set |
| NGPC | native `.ngc`; full quest to victory, game over/retry, healer, sword kills checked in headless mednafen_ngp |
| SMS / GG | native ROMs |
| PC Engine | native HuCard |
| GBA / Genesis | native ROMs |
| SNES | native ROM with the flat SNES tileset and rectangle collision |

Emulator behaviour and physical hardware are not certified by this example.
