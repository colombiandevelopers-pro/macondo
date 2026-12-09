# Lumen Land

Original world-map platformer for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, level layout and platform adaptations.

## Build

```powershell
python examples/medium/lumen_land/make_assets.py

.\macoc.exe examples/medium/lumen_land/main.maco build/exports/lumen_land.pcode

.\macoc.exe --port gb      examples/medium/lumen_land/main.maco build/exports/lumen_land.gb
.\macoc.exe --port nes     examples/medium/lumen_land/main.maco build/exports/lumen_land.nes
.\macoc.exe --port gbc     examples/medium/lumen_land/main.maco build/exports/lumen_land.gbc
.\macoc.exe --port sms     examples/medium/lumen_land/main.maco build/exports/lumen_land.sms
.\macoc.exe --port gg      examples/medium/lumen_land/main.maco build/exports/lumen_land.gg
.\macoc.exe --port pce     examples/medium/lumen_land/main.maco build/exports/lumen_land.pce
.\macoc.exe --port gba     examples/medium/lumen_land/main.maco build/exports/lumen_land.gba
.\macoc.exe --port genesis examples/medium/lumen_land/main.maco build/exports/lumen_land.bin
.\macoc.exe --port snes    examples/medium/lumen_land/main.maco build/exports/lumen_land.sfc
.\macoc.exe --port ngpc    examples/medium/lumen_land/main.maco build/exports/lumen_land.ngc
```

All commands above were build-verified locally.

## Resource selection

| Target group | Maps | Background | Audio |
|---|---|---|---|
| GB | `world_gb.json`, `level_gb.json` | baked clouds | `.m8t` |
| GBC, NES, SMS, GG, PCE, GBA, Genesis, NGPC | `world_baked.json`, `level_baked.json` | baked clouds | `.m8t` |
| SNES | `world.json`, `level_plain.json` | three parallax strips | `.m8t` → BRR |
| Desktop | generated script maps | blue sky + three parallax strips | `.wav` |
| PS1 / Dreamcast / N64 / Saturn | plain Tiled maps | three parallax strips | `.wav` |

`BG_CAPABLE` is defined in `config/constants.maco`; the inactive map/background
branch is not packaged and its `ASSET` lines are not compiled.

## Constants and modules

- Sprite IDs 10–24: hero, blob, four coin frames, goal, node and three sky
  strips.
- Tile/map IDs: `TILE_LAND` 30, `MAP_WORLD` 31, `MAP_LEVEL` 32.
- Audio: shared low-resource effect 40, music 50; desktop effects 40–43.
- Geometry: world spawn, node positions, level starts/limits, goal positions,
  lives, clear timer and HUD coordinates.

The gameplay is split into `flow/scenes.maco`, `entities/player.maco`,
`entities/enemies.maco`, `entities/items.maco` and
`entities/controller.maco`. `config/script_maps.maco` is generated only for the
desktop build and mirrors the console Tiled cells/solids.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled and launched for 6 s |
| GB / NES | native ROMs |
| GBC / SMS / GG | native ROMs |
| PC Engine | native HuCard |
| GBA / Genesis / SNES | native ROMs |
| SNES background | level map fitted in VRAM (197 unique BG tiles) |
| NGPC | native `.ngc`; world map, node entry, jump, coin pickup, damage/respawn and level clear checked in headless mednafen_ngp |

Emulator behaviour and physical hardware are not certified by this example.
