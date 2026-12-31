# AEGIS RIFT 32-BIT

Adaptive single-source showcase engineered to push all **28 32-bit Macondo ports**
to their real hardware and runtime limits from one `main.maco` source via
compile-time `#if` capability macros.

See [REPORT_32BIT.md](REPORT_32BIT.md) for the complete architectural audit of
every 32-bit port, preprocessor-vs-runtime findings, and design rationale.

## Adaptive Hardware Tiers
- **Tier 0 (`AR_POCKSTAT`) — PocketStation (`32×32` 1-bit LCD, 1,280 B RAM):**
  Zero arrays, single scalar projectile, pixel-exact word-shift VRAM scrolling,
  4×4 Bayer dithered fade, Timer 1 DAC square-wave audio, ultra-compact HUD.
- **Tier 1 (`AR_LOW_32` / tight RAM / special display) — `gba`, `jaguar`, `sega32x`, `ngage`, `vb`, `playdate`, `amiga`, `fmtowns`:**
  - `gba`: HBlank `FX_SPLIT_SCROLL` / `FX_RASTER_WAVE`, hardware `OBJ_AFFINE` rotating boss halo (`draw_sprite_ex`), `REG_BLDCNT`, `REG_MOSAIC` hitstop, `REG_WIN0` true cutout spotlight, `REG_SOUNDCNT_L` pan, SRAM save, `script_map` destructible crates.
  - `jaguar`: RLE-cached compressed map blocks + hardware blitter sprites + `.m8t` JERRY SSI audio.
  - `sega32x`: Mega Drive SGDK-wrapped tilemap/sprites/PSG (no Mode 7 assets so `plat_solid()` stays real).
  - `ngage`: Responsive portrait `176×208` HUD (`MACO_UI_*`).
  - `playdate` / `vb`: Disables blend/mosaic/window/sprite_ex to preserve 1-bit / 2bpp readability.
  - `fmtowns` / `amiga`: Respects `512`-cell array cap and `512 KiB` Chip RAM.
- **Tier 2 (`32..64` ent) — `saturn`, `pcfx`, `3do`, `gw_stm32`, `cd32`, `archimedes`, `gp32`, `pippin`:**
  Dual-layer upper-sky parallax strips (`320×128`, never occluding gameplay tiles),
  rotating `draw_sprite_ex` boss halo, blend/mosaic/window, stereo pan, cavern reverb.
  (`3do` skips dual full-width software BG blits to stay fast on ARM60; `gw_stm32`
  skips RGB565 sky bitmaps to stay inside internal STM32H7 Flash.)
- **Tier 3–4 (`80..200` ent) — `ps1` (80), `msdos`/`wasm`/`gamecube`/`wii`/`nds`/`3ds`/`psp`/`xbox` (100), `loopy`/`vita` (200):**
  Full wave scaling (up to 5 Rovers + 4 Drones + 4 Shards), 50 zero-slot sub-pool
  items (16 player bolts + 12 enemy orbs + 14 sparks + 8 ambient embers),
  destructible `script_map` crates (excluded on `loopy` whose SH-1 libc omits `malloc`),
  live `free_entities()` & tier HUD telemetry (`T4 F ...`).

## Visual & Gameplay Verification (Desktop + 3 Random 32-bit Consoles)
| Target | Core / Runtime | Tier & Telemetry | Verified Result |
| --- | --- | --- | --- |
| Desktop | `macorun.exe` | `T4`, `F 32752` | Title + gameplay + crate destroyed (`S 50`), scrolling nebula, 5 plasma bolts, embers |
| `jaguar` | `virtualjaguar_libretro.dll` | `T1`, `F 25` | Crisp 320×240, RLE map blocks, moved & scored `S 100`, `.m8t` audio (`peak 2500`) |
| `saturn` | `mednafen_saturn_libretro.dll` | `T2`, `F 22` | Dual-layer parallax (`sky_far` + `sky_mid`), Player/Rover/Shard/bolts/embers, `.wav` audio (`peak 13087`) |
| `3do` | `opera_libretro.dll` (`panafz10.bin`) | `T2`, `F 23` | Jumped to girder & grabbed Shard (`S 75`), Drone/Rover/orb/embers, `.wav` audio (`peak 6144`) |

## Verified Exports — 28/28 (100% of 32-bit fleet)

| # | Target | Output | Size | Inst. | # | Target | Output | Size | Inst. |
| ---: | --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: |
| 1 | `gba` | `gba.gba` | 23,816 B | 1442 | 15 | `loopy` | `loopy.bin` | 2,097,152 B | 1533 |
| 2 | `ps1` | `ps1.cue` | 69 B (+bin) | 1556 | 16 | `fmtowns` | `fmtowns.iso` | 800,768 B | 1429 |
| 3 | `saturn` | `saturn.cue` | 72 B (+iso) | 1546 | 17 | `amiga` | `amiga.adf` | 901,120 B | 1387 |
| 4 | `jaguar` | `jaguar.cof` | 99,344 B | 1205 | 18 | `ngage` | `ngage.sis` | 497,508 B | 1379 |
| 5 | `msdos` | `msdos.exe` | 1,047,552 B | 1617 | 19 | `vita` | `vita.vpk` | 248,463 B | 1611 |
| 6 | `wasm` | `wasm.html` | 2,588,052 B | 1617 | 20 | `vb` | `vb.vb` | 1,048,576 B | 1271 |
| 7 | `gamecube` | `gamecube.dol` | 338,944 B | 1617 | 21 | `playdate` | `playdate.pdx` | 401,127 B | 1211 |
| 8 | `wii` | `wii.dol` | 621,504 B | 1617 | 22 | `gw_stm32` | `gw_stm32.bin` | 193,344 B | 1552 |
| 9 | `nds` | `nds.nds` | 1,286,000 B | 1617 | 23 | `sega32x` | `sega32x.32x` | 524,288 B | 1205 |
| 10 | `3ds` | `3ds.3dsx` | 1,282,356 B | 1617 | 24 | `pockstat` | `pockstat.gme` | 134,976 B | 227 |
| 11 | `psp` | `psp.pbp` | 1,348,800 B | 1617 | 25 | `cd32` | `cd32.iso` | 1,228,800 B | 1554 |
| 12 | `xbox` | `xbox.xbe` | 634,880 B | 1617 | 26 | `archimedes` | `archimedes.img` | 737,280 B | 1554 |
| 13 | `pcfx` | `pcfx.cue` | 70 B (+bin) | 1476 | 27 | `gp32` | `gp32.fxe` | 60,108 B | 1554 |
| 14 | `3do` | `3do.iso` | 2,637,824 B | 1548 | 28 | `pippin` | `pippin.iso` | 989,184 B | 1554 |

## Build
```powershell
python examples/showcase/aegis_rift_32bit/make_assets.py
.\macoc.exe examples/showcase/aegis_rift_32bit/main.maco examples/showcase/aegis_rift_32bit/main.pcode
.\macoc.exe --port ps1    examples/showcase/aegis_rift_32bit/main.maco build/exports/aegis_rift_32bit.cue
.\macoc.exe --port gba    examples/showcase/aegis_rift_32bit/main.maco build/exports/aegis_rift_32bit.gba
.\macoc.exe --port saturn examples/showcase/aegis_rift_32bit/main.maco build/exports/aegis_rift_32bit.cue
```
