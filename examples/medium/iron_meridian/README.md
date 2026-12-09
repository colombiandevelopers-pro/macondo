# Iron Meridian

Original run-and-gun for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, rules and platform adaptations.

## Build

```powershell
python examples/medium/iron_meridian/make_assets.py

.\macoc.exe examples/medium/iron_meridian/main.maco build/exports/iron_meridian.pcode

.\macoc.exe --port gb      examples/medium/iron_meridian/main.maco build/exports/iron_meridian.gb
.\macoc.exe --port gbc     examples/medium/iron_meridian/main.maco build/exports/iron_meridian.gbc
.\macoc.exe --port nes     examples/medium/iron_meridian/main.maco build/exports/iron_meridian.nes
.\macoc.exe --port sms     examples/medium/iron_meridian/main.maco build/exports/iron_meridian.sms
.\macoc.exe --port gg      examples/medium/iron_meridian/main.maco build/exports/iron_meridian.gg
.\macoc.exe --port pce     examples/medium/iron_meridian/main.maco build/exports/iron_meridian.pce
.\macoc.exe --port gba     examples/medium/iron_meridian/main.maco build/exports/iron_meridian.gba
.\macoc.exe --port genesis examples/medium/iron_meridian/main.maco build/exports/iron_meridian.bin
.\macoc.exe --port snes    examples/medium/iron_meridian/main.maco build/exports/iron_meridian.sfc
.\macoc.exe --port ngpc    examples/medium/iron_meridian/main.maco build/exports/iron_meridian.ngc
```

All commands above were build-verified locally.

## Resource selection

| Target group | Sprites / tiles | Maps | Audio |
|---|---|---|---|
| GB, GBC, NGPC, NES | `assets/gb/*`, `assets/gb/jungle_tiles.png` | `level_gb.json`, `title_gb.json` | `.m8t` |
| SNES | colour sprites, `assets/snes_tiles.png` | `level_snes.json`, `title_snes.json` | `.m8t` → BRR |
| SMS, GG, PCE, GBA, Genesis | colour sprites, `assets/jungle_tiles.png` | `level.json`, `title.json` | `.m8t` |
| Desktop | colour sprites, `default.ttf` | generated script map + `title.json` | `.wav` |

`BG_CAPABLE` selects the jungle backdrop sprite; other targets use the Tiled
scenery only.

## Constants and modules

- Sprite IDs 10–24: commando, bullet, enemy bullet, soldier, drone, turret,
  spread and 1UP pickups, core boss.
- Tile/map IDs: `TILE_JUNGLE` 30, `MAP_LEVEL` 31, `MAP_TITLE` 32.
- Audio: shared low-resource effect 40, music 50; PCM targets use effects 40–45.
- Geometry: sector starts/limits, boss positions and HP, checkpoints, lives,
  shot delays, spread duration, HUD coordinates.

Gameplay lives in `flow/scenes.maco`, `entities/player.maco`,
`entities/projectiles.maco`, `entities/enemies.maco`, `entities/items.maco` and
`entities/controller.maco`.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled |
| GB / GBC | native ROMs |
| NES | native MMC3 ROM (code-banked profile) |
| SMS / GG / PC Engine | native ROMs |
| GBA / Genesis / SNES | native ROMs |
| NGPC | native `.ngc` |

Emulator behaviour and physical hardware are not certified by this example.
