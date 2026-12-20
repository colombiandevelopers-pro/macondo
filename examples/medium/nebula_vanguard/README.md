# Nebula Vanguard

Original Galaga-inspired vertical shooter for the Macondo native console ports.
See [GAMEPLAY.md](GAMEPLAY.md) for controls, rules, sectors and platform
adaptations.

## Build

```powershell
python examples/medium/nebula_vanguard/make_assets.py

.\macoc.exe examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.pcode

.\macoc.exe --port gb      examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.gb
.\macoc.exe --port nes     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.nes
.\macoc.exe --port gbc     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.gbc
.\macoc.exe --port sms     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.sms
.\macoc.exe --port gg      examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.gg
.\macoc.exe --port pce     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.pce
.\macoc.exe --port gba     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.gba
.\macoc.exe --port genesis examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.bin
.\macoc.exe --port snes    examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.sfc
.\macoc.exe --port ps1     examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.cue
.\macoc.exe --port ngpc    examples/medium/nebula_vanguard/main.maco build/exports/nebula_vanguard.ngc
```

The PS1 command writes both `nebula_vanguard.cue` and `nebula_vanguard.bin`.

The game was build-verified for every command above with the local toolchain.

## Resource selection

| Target group | Sprites / map | Audio | Background |
|---|---|---|---|
| GB | `assets/gb/*.bmp`, `assets/gb/space_tiles.png`, `assets/maps/*_gb.json` | `.m8t` | Tiled stage + two star actors |
| NGPC | colour `assets/*.bmp`, `assets/space_tiles.png`, `assets/maps/*.json` | `.m8t` | Tiled stage + two star actors |
| NES, GBC, SMS, GG, PCE, GBA, Genesis | colour `assets/*.bmp`, `assets/space_tiles.png`, `assets/maps/*.json` | `.m8t` | Tiled stage + star actors |
| SNES | colour sprites and Tiled stages | `.m8t` (converted to BRR) | Tiled stage + star actors |
| PS1 | colour sprites and Tiled stages | `.wav` (converted to SPU ADPCM) | Tiled stage (static star accents in the map) |
| Desktop | colour sprites and `assets/starfield_*.png` | `.wav` | real `start_scroll` bitmap layer |

The inactive branch is removed by `#if`, so a GB ROM does not contain WAVs,
desktop starfields or colour maps.

## Code constants and modules

`config/constants.maco` centralises every resource ID:

- sprites `SPR_SHIP` … `SPR_STAR_NEAR` (10–17),
- desktop starfields `SPR_STARFIELD_1/2` (18–19),
- tile and map IDs `TILE_SPACE` (30) and `MAP_STAGE_1/2` (31–32),
- audio IDs `SFX_*` (40–42) and `MUSIC_THEME` (50),
- HUD coordinates, view metrics, camera base, star count and speed constants.

The gameplay is split into slots, player, enemies, stars, scene flow and
controller modules. Entity order reserves type 0/1/2 and places real actors at
type 3+, so no automatic platform physics or horizontal map transition runs.

## Verification

The build matrix used in this repository produced:

| Target | Result |
|---|---|
| Desktop P-code | compiled and launched for 6 s |
| GB | native ROM |
| NES | NROM-256 native ROM |
| GBC | native ROM |
| SMS / GG | native ROMs |
| PC Engine | native HuCard |
| GBA | native ROM; title, stage entry, fire/scoring and audio checked in headless mGBA |
| Genesis | native ROM; title, stage entry, fire/scoring and audio checked in headless Genesis Plus GX |
| SNES | native ROM, 49 unique background tiles |
| PS1 | native CUE/BIN; title, 40-enemy stage, fire/scoring and SPU audio checked in headless PCSX-ReARMed |
| NGPC | native `.ngc`; boot, movement, shot kills and scoring checked in headless mednafen_ngp |

Emulator behaviour and physical hardware are not certified by this example.
