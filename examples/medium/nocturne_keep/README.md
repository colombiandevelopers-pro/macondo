# Nocturne Keep

Original gothic action-platformer for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, subweapons, loot, boss phases and
per-platform adaptations.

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

All commands above are build-verified locally. The GB/GBC ROMs stay inside the
32 KiB cartridge window, the NES export uses the MMC3 code-banked profile, and
the SNES export uses 359 of the 384 BG VRAM tiles across both stages.

## Resource selection

| Target group | Sprites / tiles | Maps | Backdrops | Audio |
|---|---|---|---|---|
| GB, GBC, NGPC, NES | `assets/gb/*`, `assets/gb/keep_tiles.png` | `level_1_gb.json`, `level_2_gb.json` | — | `.m8t` |
| SMS, GG | `assets/gb/*` compact cast, `assets/keep_tiles_compact.png` | `level_1_compact.json`, `level_2_compact.json` | — | `.m8t` |
| PCE, GBA, Genesis | colour sprites, `assets/keep_tiles.png` | `level_1.json`, `level_2.json` | — | `.m8t` |
| SNES | colour sprites, `assets/snes_tiles.png` | `level_1_snes.json`, `level_2_snes.json` | `backdrop_snes.bmp`, `backdrop_crypt_snes.bmp` | `.m8t` → BRR |
| Desktop | colour sprites, `assets/keep_tiles.png` | generated script maps | `backdrop*.bmp` + 4 PNG parallax strips | `.wav` |
| PS1 / Dreamcast / N64 / Saturn | colour sprites, `assets/keep_tiles.png` | `level_1.json`, `level_2.json` | `backdrop.bmp`, `backdrop_crypt.bmp` | `.wav` |

`BG_CAPABLE` decides whether painted backdrops are declared. Desktop draws a
full 320×240 base plus two parallax strips per stage; SNES gets 256×224
low-unique-tile BMP scenes so both fit the BG2 tile budget. Single-layer
targets keep the scenery inside the Tiled map.

## Constants and modules

- Sprites 10–36: hero, whip tip/chain, bat, ghoul, skeleton, bone, candle,
  relic candle, heart, potion, dagger, axe, holy water, flame, rosary, crest,
  Warden, enraged Warden, wraith frames.
- Backdrop sprites 37–38 (full BMP) and 46–49 (desktop parallax strips).
- Tile/map IDs: `TILE_KEEP` 60, `MAP_LEVEL_1` 61, `MAP_LEVEL_2` 62.
- Audio: shared low-resource effect 40, music 50; PCM targets use effects
  40–45.
- Geometry and layout: stage starts/limits, checkpoints, arena gate, boss HP,
  HP/lives/hearts, attack and boss cooldowns, text grids and HUD coordinates.

Gameplay lives in `flow/scenes.maco`, `entities/player.maco`,
`entities/combat.maco`, `entities/enemies.maco`, `entities/items.maco` and
`entities/controller.maco`. `config/script_maps.maco` is generated for desktop
only and mirrors both combined Tiled levels.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled |
| GB / GBC | 32 KiB native ROMs |
| NES | native MMC3 code-banked ROM |
| SMS / Game Gear | 32 KiB native ROMs (16-tile compact keep sheet) |
| PC Engine | 48 KiB native HuCard image |
| GBA / Genesis / SNES | native ROMs |
| NGPC | native `.ngc` |

Emulator behaviour and physical hardware are not certified by this example.
Smoke screenshots were checked with headless libretro cores (Gambatte, Nestopia,
Snes9x, mGBA) during development.
