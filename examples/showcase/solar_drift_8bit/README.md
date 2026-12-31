# SOLAR DRIFT 8-BIT

Adaptive single-source showcase designed to push Macondo's 8-bit ports to their
real hardware limits using compile-time `#if` capability macros.

## What it demonstrates
- **Raised entity budgets (`MACONDO_MAX_ENTITIES = 16`):** `gb`, `gbc`, `megaduck`,
  `sms`, `gg`, `pce`, `ngpc`, `wswan` and `x16` automatically spawn extra rovers,
  aerial drones and solar cores. Tight 8-entity targets (`nes`, `msx`, `sg1000`,
  `coleco`, `c64`, software-bitmap systems) keep compact staggered waves.
- **Lightweight array sub-pools:** Player/enemy projectiles and explosion sparks
  live in compact global `int[]` arrays (≤ 45 cells total) and draw with
  `draw_sprite_world()`, spending **zero** entity slots.
- **Multi-band raster parallax (`set_hdma_effect`):** `pce`, `gb`, `gbc`,
  `megaduck`, `sms`, `gg` and `nes` split the sky/horizon band from the scrolling
  canyon below the fixed top HUD.
- **Dual-plane hardware scroll (`set_layer_scroll`):** `ngpc`, `wswan` and `x16`.
- **Spotlight storm window (`set_window`):** `gb`, `gbc`, `megaduck`, `ngpc`,
  `wswan` in Sector 2.
- **PPUMASK emphasis tint (`set_blend`):** `nes` (and desktop).
- **Stereo positional audio (`set_audio_pan`):** `gb`, `gbc`, `megaduck`, `gg`,
  `pce`, `ngpc`, `wswan`.
- **Destructible solar crates (`MACONDO_HAS_MAP_OVERLAY`):** Live VRAM tile edits
  via `map_get` / `map_set` / `map_set_solid`.
- **BG-baked giant boss:** Sector 2's boss torso lives in background tiles (0
  sprites spent on the hull); only its `BossEye` weak point uses a sprite.

## Verified native builds — 46/46 (100% of 8-bit fleet + `wswan`)

| Group | Target | Output | Size | Tier / key features |
| --- | --- | --- | ---: | --- |
| Desktop | `windows` | `solar_drift_8bit.pcode` | 35,870 B | Full WAV audio, 2-strip parallax BG, save, full sub-pool |
| Core 8-bit (16 ent) | `gb` | `gb.gb` | 131,072 B | **16 ent**, MBC5, `FX_SPLIT_SCROLL`, `NR51` pan, `MAP_OVERLAY` |
| Core 8-bit (16 ent) | `gbc` | `gbc.gbc` | 65,536 B | **16 ent**, 8 pal, `FX_SPLIT_SCROLL`, `NR51` pan, `MAP_OVERLAY` |
| Core 8-bit (16 ent) | `megaduck` | `megaduck.bin` | 131,072 B | **16 ent**, banked, `FX_SPLIT_SCROLL` |
| Core 8-bit (16 ent) | `sms` | `sms.sms` | 65,536 B | **16 ent**, 4 bpp, `FX_SPLIT_SCROLL`, `MAP_OVERLAY` |
| Core 8-bit (16 ent) | `gg` | `gg.gg` | 65,536 B | **16 ent**, 4 bpp, `FX_SPLIT_SCROLL`, stereo port `0x06` |
| Core 8-bit (16 ent) | `pce` | `pce.pce` | 57,344 B | **16 ent**, 4 bpp BAT, `FX_SPLIT_SCROLL`/`FX_RASTER_WAVE`, PSG pan |
| Core 8-bit (16 ent) | `ngpc` | `ngpc.ngc` | 131,072 B | **16 ent**, dual `SCR1/SCR2`, T6W28 pan, `MAP_OVERLAY` |
| Core 8-bit (16 ent) | `wswan` | `wswan.ws` | 131,072 B | **16 ent**, dual `screen1/2`, `maco_ws_set_*`, `MAP_OVERLAY` |
| Core 8-bit (16 ent) | `x16` | `x16.prg` | 30,263 B | **16 ent**, VERA 4 bpp L0/L1 12-bit HW scroll |
| Core 8-bit (8 ent) | `nes` | `nes.nes` | 65,552 B | MMC3, `PPUMASK` blend tint, `FX_SPLIT_SCROLL`, `MAP_OVERLAY` |
| TMS9918 / MSX | `sg1000` | `sg1000.sg` | 131,072 B | Sega mapper banked (1 KiB RAM safe) |
| TMS9918 / MSX | `coleco` | `coleco.col` | 131,072 B | MegaCart banked (1 KiB RAM safe) |
| TMS9918 / MSX | `msx` | `msx.rom` | 65,536 B | 8-phase scroll, staggered waves |
| TMS9918 / MSX | `msx2` | `msx2.rom` | 65,536 B | V9938 Graphic 3, Sprite Mode 2 |
| Commodore | `c64` | `c64.prg` | 30,557 B | VIC-II `$D016` fine scroll + raster IRQ |
| Commodore | `c128` | `c128.prg` | 30,666 B | VIC-IIe + 2 MHz vertical border |
| Commodore | `mega65` | `mega65.prg` | 30,561 B | 40.5 MHz VIC-II/SID |
| Commodore | `plus4` | `plus4.prg` | 28,186 B | TED hires |
| Commodore | `vic20` | `vic20.prg` | 20,326 B | `SD_ULTRA_TINY` playable tier |
| Atari / Lynx | `atari8` | `atari8.xex` | 20,590 B | `SD_ULTRA_TINY` playable tier |
| Atari / Lynx | `atari5200` | `atari5200.a52` | 32,768 B | ANTIC Mode E |
| Atari / Lynx | `atari7800` | `atari7800.a78` | 32,896 B | `SD_ULTRA_TINY` + `draw_sprite` (fits 4 KiB RAM) |
| Atari / Lynx | `lynx` | `lynx.lnx` | 38,134 B | 4 bpp, separated A/B/PAUSE |
| Wave 2 / Level 3 | `zx` | `zx.tap` | 30,077 B | ULA bitmap |
| Wave 2 / Level 3 | `zxnext` | `zxnext.nex` | 33,280 B | 28 MHz + AY |
| Wave 2 / Level 3 | `samcoupe` | `samcoupe.mgt` | 819,200 B | MODE 1 + SAA1099 |
| Wave 2 / Level 3 | `x1` | `x1.d88` | 348,848 B | CRTC scroll + AY |
| Wave 2 / Level 3 | `cpc` | `cpc.dsk` | 194,816 B | Mode 1 + AY (`BUTTON_START` fixed) |
| Wave 2 / Level 3 | `apple2` | `apple2.dsk` | 143,360 B | `SD_MICRO_BUILD` ProDOS disk |
| Wave 2 / Level 3 | `bbc` | `bbc.ssd` | 102,400 B | `SD_ULTRA_TINY` + `draw_sprite` DFS |
| Level 1 / 2 | `svision` | `svision.sv` | 32,768 B | 2 bpp LCD `XPOS` scroll |
| Level 1 / 2 | `arduboy` | `arduboy.hex` | 38,689 B | ATmega32u4 2.5 KiB RAM |
| Level 1 / 2 | `oric` | `oric.tap` | 28,872 B | HIRES serial attributes |
| Level 1 / 2 | `dragon` | `dragon.cas` | 20,890 B | 6809 PMODE 4 |
| Level 1 / 2 | `thomson` | `thomson.k7` | 19,924 B | 6809 MO5 forme/couleur |
| Level 1 / 2 | `uzebox` | `uzebox.uze` | 25,640 B | `SD_ULTRA_TINY` (fits 4 KiB SRAM) |
| Phase / R&D | `pc88` | `pc88.d88` | 348,848 B | `SD_MICRO_BUILD` (66.5% limit) |
| Phase / R&D | `pokemini` | `pokemini.min` | 65,536 B | Fixed `plat_console.c` guards (3.1% limit) |
| Phase / R&D | `coco` | `coco.ccc` | 32,768 B | `SD_ULTRA_TINY` 6809 |
| Phase / R&D | `astrocade` | `astrocade.bin` | 262,144 B | `SD_ULTRA_TINY` |
| Nano / Direct-ASM | `vmu` | `vmu.vms` | 18,432 B | `fallback_scene.maco` (no arrays) |
| Nano / Direct-ASM | `vectrex` | `vectrex.vec` | 3,577 B | `fallback_scene.maco` |
| Nano / Direct-ASM | `atari2600` | `atari2600.a26` | 4,096 B | `fallback_scene.maco` |
| Nano / Direct-ASM | `channelf` | `channelf.bin` | 8,192 B | `fallback_scene.maco` |
| Nano / Direct-ASM | `odyssey2` | `odyssey2.bin` | 3,072 B | `fallback_scene.maco` |
| Nano / Direct-ASM | `gamecom` | `gamecom.bin` | 32,768 B | `fallback_scene.maco` |

## Verified 16-bit builds — 15/15 (100%)

| Target | Output | Size | Notes |
| --- | --- | ---: | --- |
| `genesis` | `genesis.bin` | 131,072 B | Native SGDK |
| `snes` | `snes.sfc` | 524,288 B | `snes_unscaled: true` (6.2% limit) |
| `pico` | `pico.bin` | 131,072 B | Sega Pico |
| `segacd` | `segacd.cue` | 72 B (+bin) | Bootable ISO/CUE |
| `neogeo` | `neogeo.zip` | 38,103 B | MAME set + XML |
| `neogeocd` | `neogeocd.cue` | 74 B (+bin) | Bootable ISO/CUE |
| `wswan` | `wswan.ws` | 131,072 B | 16 ent, dual `screen1/2`, `maco_ws_set_*` |
| `intv` | `intv.int` | 4,096 B | `fallback_scene.maco` |
| `ti99` | `ti99.bin` | 16,384 B | `sector1_ti99.json` + GCC 4.4 key fix (50% limit) |
| `cdi` | `cdi.cue` | 69 B (+bin) | CD-i image |
| `x68000` | `x68000.xdf` | 1,261,568 B | Sharp X68000 floppy |
| `atarist` | `atarist.st` | 737,280 B | Atari ST floppy |
| `pc98` | `pc98.hdm` | 1,261,568 B | NEC PC-98 2HD image |
| `supracan` | `supracan.bin` | 193,232 B | Super A'Can |
| `vsmile` | `vsmile.bin` | 131,072 B | `fallback_scene.maco` |

## Verified 32-bit builds — 28/28 (100%)

| Target | Output | Size | Target | Output | Size |
| --- | --- | ---: | --- | --- | ---: |
| `gba` | `gba.gba` | 19,820 B | `vita` | `vita.vpk` | 188,498 B |
| `ps1` | `ps1.cue` | 69 B (+bin) | `pcfx` | `pcfx.cue` | 70 B (+bin) |
| `saturn` | `saturn.cue` | 72 B (+iso) | `3do` | `3do.iso` | 2,637,824 B |
| `jaguar` | `jaguar.cof` | 98,336 B | `loopy` | `loopy.bin` | 2,097,152 B |
| `sega32x` | `sega32x.32x` | 524,288 B | `fmtowns` | `fmtowns.iso` | 536,576 B |
| `vb` | `vb.vb` | 1,048,576 B | `amiga` | `amiga.adf` | 901,120 B |
| `msdos` | `msdos.exe` | 1,041,408 B | `cd32` | `cd32.iso` | 1,228,800 B |
| `wasm` | `wasm.html` | 2,597,492 B | `ngage` | `ngage.sis` | 198,368 B |
| `gamecube` | `gamecube.dol` | 333,824 B | `playdate` | `playdate.pdx` | 136,583 B |
| `wii` | `wii.dol` | 616,256 B | `gw_stm32` | `gw_stm32.bin` | 161,120 B |
| `nds` | `nds.nds` | 1,293,680 B | `pockstat` | `pockstat.gme` | 134,976 B |
| `3ds` | `3ds.3dsx` | 1,289,168 B | `archimedes` | `archimedes.img` | 737,280 B |
| `psp` | `psp.pbp` | 1,353,984 B | `gp32` | `gp32.fxe` | 56,380 B |
| `xbox` | `xbox.xbe` | 626,688 B | `pippin` | `pippin.iso` | 722,944 B |

## Verified 64-bit builds — 11/11 (100%)

| Target | Output | Size | Target | Output | Size |
| --- | --- | ---: | --- | --- | ---: |
| `windows` | `windows.pcode` | 36,366 B | `switch` | `switch.nro` | 1,347,117 B |
| `linux` | `linux.pcode` | 36,366 B | `ps2` | `ps2.iso` | 3,174,400 B |
| `macos` | `macos.pcode` | 36,366 B | `android` | `android.apk` | 1,184,304 B |
| `dreamcast` | `dreamcast.cdi` | 3,376,645 B | `xbox360` | `xbox360.xex` | 577,536 B |
| `n64` | `n64.z64` | 1,310,720 B | `ps3` | `ps3.self` | 140,096 B |
| `portmaster` | `portmaster.zip` | 1,193,816 B | — | — | — |

**Grand total: 99 / 99 `--port` targets (100%) exported cleanly from one single `main.maco` source.**

## Generate assets & build

```powershell
python examples/showcase/solar_drift_8bit/make_assets.py
.\macoc.exe examples/showcase/solar_drift_8bit/main.maco build/solar_drift_8bit.pcode
.\macoc.exe --port gb    examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.gb
.\macoc.exe --port gbc   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.gbc
.\macoc.exe --port nes   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.nes
.\macoc.exe --port sms   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.sms
.\macoc.exe --port gg    examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.gg
.\macoc.exe --port pce   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.pce
.\macoc.exe --port ngpc  examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.ngc
.\macoc.exe --port msx   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.rom
.\macoc.exe --port c64   examples/showcase/solar_drift_8bit/main.maco build/exports/solar_drift_8bit.prg
```
