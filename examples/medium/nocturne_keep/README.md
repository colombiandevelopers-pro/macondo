# Nocturne Keep

Original gothic action-platformer for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, rules and platform adaptations.

## Build

```powershell
python examples/medium/nocturne_keep/make_assets.py

.\macoc.exe examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.pcode

.\macoc.exe --port gb      examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.gb
.\macoc.exe --port gbc     examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.gbc
.\macoc.exe --port nes     examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.nes
.\macoc.exe --port sms     examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.sms
.\macoc.exe --port gg      examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.gg
.\macoc.exe --port pce     examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.pce
.\macoc.exe --port gba     examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.gba
.\macoc.exe --port genesis examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.bin
.\macoc.exe --port snes    examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.sfc
.\macoc.exe --port ngpc    examples/medium/nocturne_keep/main.maco build/exports/nocturne_keep.ngc
```

All commands above were build-verified locally.

## Resource selection

| Target group | Sprites / tiles | Maps | Audio |
|---|---|---|---|
| GB, GBC, NGPC, NES | `assets/gb/*`, `assets/gb/keep_tiles.png` | `level_gb.json`, `title_gb.json` | `.m8t` |
| SNES | colour sprites, `assets/snes_tiles.png` | `level_snes.json`, `title_snes.json` | `.m8t` → BRR |
| SMS, GG, PCE, GBA, Genesis | colour sprites, `assets/keep_tiles.png` | `level.json`, `title.json` | `.m8t` |
| Desktop | colour sprites, `default.ttf` | generated script map + `title.json` | `.wav` |
| PS1 / Dreamcast / N64 / Saturn | colour sprites | `level.json`, `title.json` | `.wav` |

`BG_CAPABLE` decides whether the night backdrop sprite is packaged and drawn;
single-layer targets keep the scenery inside the Tiled map.

## Constants and modules

- Sprite IDs 10–25: hero, whip, bat, ghoul, skeleton, bone, candle, heart and boss.
- Tile/map IDs: `TILE_KEEP` 30, `MAP_LEVEL` 31, `MAP_TITLE` 32.
- Audio: shared low-resource effect 40, music 50; PCM targets use effects 40–45.
- Geometry: level starts and limits, boss positions and HP, HP/lives, attack and
  invulnerability timers, HUD coordinates.

Gameplay lives in `flow/scenes.maco`, `entities/player.maco`,
`entities/combat.maco`, `entities/enemies.maco`, `entities/items.maco` and
`entities/controller.maco`. `config/script_maps.maco` is generated for desktop
only and mirrors the combined Tiled level.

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
