# Macondo Hardware Capability Tech Examples

Each directory demonstrates a category of optional hardware-accelerated builtins.
Every call is guarded with `#if MACONDO_HAS_*` preprocessor flags so the exact
same `.maco` script compiles and runs safely even on consoles where a given
hardware feature is not available. The demos ship with original generated
sprites, backdrops and tone scores so every feature has something visible or
audible to exercise.

## Categories

| Folder | Builtins demonstrated | Guards | Bundled assets |
| --- | --- | --- | --- |
| `layers_and_modes/` | `set_video_mode`, `set_layer_scroll`, `set_layer_affine`, `set_hdma_effect` | `MACONDO_HAS_VIDEO_MODES`, `MACONDO_HAS_AFFINE_BG`, `MACONDO_HAS_HDMA_EFFECTS` | Mode 7 sunset-grid backdrop (`mode7_world.bmp`, `mode7_world_snes.bmp`) + `orbiter.bmp` |
| `transforms/` | `draw_sprite_ex` (scale, rotation, flip, alpha) | `MACONDO_HAS_SPRITE_EX` | `ring_field.bmp` + `spinner.bmp`, `orb.bmp`, `gem.bmp` |
| `blend_and_effects/` | `set_blend`, `set_mosaic`, `set_window` | `MACONDO_HAS_BLEND`, `MACONDO_HAS_MOSAIC`, `MACONDO_HAS_WINDOW` | `test_card.bmp` + `flame.bmp`, `bubble.bmp`, `crystal.bmp` |
| `audio_advanced/` | `set_reverb`, `set_audio_pan` | `MACONDO_HAS_REVERB`, `MACONDO_HAS_AUDIO_PAN` | `studio.bmp`, `speaker.bmp`, `ping`/`chime` SFX and `echo_theme` loop (`.m8t` + `.wav`) |
| `combined_showcase/` | Basic Mode 7 demo: rotating floor, parallax sky and projected spinning sprites (`VIDEO_MODE_MODE7`, `set_layer_affine`, `set_layer_scroll`, `draw_sprite_ex`) | `MACONDO_MODE7`, `MACONDO_HAS_BACKGROUND`, `MACONDO_HAS_SPRITE_EX` | Checkered ground (`floor.bmp`), sky strips (`sky.bmp`, `sky_snes.bmp`), `spinner.bmp`, `gem.bmp`, `shadow.bmp` |
| `video_with_sound/` | `ASSET video`, `play_video`, `pause_video`, `stop_video` (`pl_mpeg` MPEG-1 streaming, PS1 hardware MDEC BS v2, MVID v2 + IMA ADPCM) | Platform macros (`MACONDO_WINDOWS`, `PS2`, `DREAMCAST`, `PS1`, etc.); sprite/tone fallback elsewhere | Source `OVERGROWN - Blender Feature Film (Teaser).mp4` (1:21), full-length `assets/video.mpg` (4.92 MB, MPEG-1/MP2), fallback sprites + `theme` loop. See `video_with_sound/README.md` |

## Assets

All resources are original and regenerated deterministically with:

```powershell
python examples/tech/make_assets.py
```

- Sprites are 16x16 24-bit BMPs using at most three opaque colours plus magenta
  transparency, so the same files are valid on desktop, 16-bit and 8-bit ports.
- Full-frame backdrops are 320x240 BMPs declared only under
  `#if MACONDO_HAS_BACKGROUND` (desktop, SNES, PS1, Dreamcast, Saturn, N64 and
  other bitmap-background targets). `layers_and_modes` and `combined_showcase`
  also provide 256x224 `_snes` variants selected with `#if MACONDO_SNES` to
  stay inside the SNES BG2 tile budget.
- Audio uses `.m8t` tone scores on `MACONDO_LOW_RESOURCE` targets and 16 kHz
  mono PCM `.wav` companions everywhere else. The audio demo loops
  `echo_theme`, plays `ping` every 48 frames (and `chime` with `A`) so pan and
  reverb changes are easy to hear.
- On targets without `MACONDO_HAS_SPRITE_EX`, the demos fall back to a normal
  entity sprite so the bundled artwork is still visible.
- `video_with_sound` ships the full `1:21` (`81.09 s`) teaser in
  `assets/video.mpg` (`4.92 MB`, MPEG-1 + MP2 `32 kHz` mono, letterboxed
  `320x240 @ 24 fps`). Desktop, PS2 (`ASSETS/VIDEO_<id>.BIN;1` on `.iso`), and
  Dreamcast (`/cd/ASSETS/VIDEO_<id>.BIN` on `.cdi`) stream it via vendored MIT
  `pl_mpeg` with a `64 KiB` buffer. PlayStation 1 (`ps1`) transcodes to real
  **hardware MDEC BS v2** sectors in `VIDEO.DAT` (`320x240 @ 15 fps` + `12 KiB`
  circular SPU ADPCM ring, `~96 KiB` main RAM). Saturn and N64 use **MVID v2**
  (keyframes, scene-cut per-keyframe palettes, repeat-frame packets, and 4-bit
  block IMA ADPCM audio). See `video_with_sound/README.md` for full profiles
  and CLI options (`--format mpeg|mvid`, `--bitrate`, `--colors`, `--keyint`,
  `--mvid-version`).

## Constants

- Video modes: `VIDEO_MODE_TILE` (0), `VIDEO_MODE_PARALLAX` (1), `VIDEO_MODE_AFFINE` (2), `VIDEO_MODE_HIRES` (3), `VIDEO_MODE_BITMAP` (4), `VIDEO_MODE_256C` (5), `VIDEO_MODE_OFFSET_TILE` (6), `VIDEO_MODE_MODE7` (7)
- Blend modes: `BLEND_NONE` (0), `BLEND_ALPHA` (1), `BLEND_ADD` (2), `BLEND_SUB` (3), `BLEND_SHADOW` (4)
- HDMA / raster effects: `FX_NONE` (0), `FX_RASTER_WAVE` (1), `FX_MODE7_ROAD` (2), `FX_SKY_GRADIENT` (3), `FX_SPLIT_SCROLL` (4)

## Build & Run (Desktop)

Compile each `.pcode` next to its `main.maco` (or copy its `assets/` directory
beside the `.pcode`) so the relative `assets/...` paths resolve:

```powershell
.\macoc.exe examples/tech/layers_and_modes/main.maco examples/tech/layers_and_modes/main.pcode
.\macorun.exe examples/tech/layers_and_modes/main.pcode
.\macoc.exe examples/tech/transforms/main.maco examples/tech/transforms/main.pcode
.\macorun.exe examples/tech/transforms/main.pcode
.\macoc.exe examples/tech/blend_and_effects/main.maco examples/tech/blend_and_effects/main.pcode
.\macorun.exe examples/tech/blend_and_effects/main.pcode
.\macoc.exe examples/tech/audio_advanced/main.maco examples/tech/audio_advanced/main.pcode
.\macorun.exe examples/tech/audio_advanced/main.pcode
.\macoc.exe examples/tech/combined_showcase/main.maco examples/tech/combined_showcase/main.pcode
.\macorun.exe examples/tech/combined_showcase/main.pcode
.\macoc.exe examples/tech/video_with_sound/main.maco examples/tech/video_with_sound/main.pcode
.\macorun.exe examples/tech/video_with_sound/main.pcode
```

## Check Console Portability

```powershell
.\macoc.exe --port snes examples/tech/layers_and_modes/main.maco build/tech_layers_snes.sfc
.\macoc.exe --port gba examples/tech/transforms/main.maco build/tech_transforms_gba.gba
.\macoc.exe --port genesis examples/tech/layers_and_modes/main.maco build/tech_layers_genesis.bin
.\macoc.exe --port ps1 examples/tech/transforms/main.maco build/tech_transforms_ps1.cue
.\macoc.exe --port ps2 examples/tech/combined_showcase/main.maco build/tech_combined_ps2.iso
.\macoc.exe --port gb examples/tech/blend_and_effects/main.maco build/tech_blend_gb.gb
.\macoc.exe --port nes examples/tech/blend_and_effects/main.maco build/tech_blend_nes.nes
.\macoc.exe --port pce examples/tech/audio_advanced/main.maco build/tech_audio_pce.pce
```

## Hardware Backend Status

| Platform | Modes / Scroll | Mode 7 / Affine | HDMA / Raster | Sprite Ex | Blend / Shadow | Mosaic | Window | Reverb | Stereo Pan |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Desktop (Raylib) | Preview | Preview | Preview | **Yes** | **Yes** | **Yes** | **Yes** | State | State |
| SNES (`PVSnesLib`) | **Yes** (0-7) | **Yes** (M7A-D) | **Yes** (Ch 6) | Stub | **Yes** (Color Math) | **Yes** | **Yes** | **Yes** (SPC700) | **Yes** (SPC700) |
| GBA (`devkitARM`) | **Yes** (0/2/3/4) | — | — | **Yes** (`OBJ_AFFINE`) | **Yes** (`BLDCNT`) | **Yes** | **Yes** | — | — |
| Genesis (`SGDK`) | **Yes** (`BG_A/B`) | — | **Yes** (`HSCROLL_LINE`) | — | **Yes** (S/H) | — | **Yes** | — | — |
| PS1 (`PSn00bSDK`) | — | — | — | **Yes** (`POLY_F4`) | **Yes** (`DR_TPAGE`) | — | — | **Yes** (SPU) | **Yes** (SPU) |
| GB / GBC (`GBDK-2020`) | **Yes** (`BKG/WIN`) | — | — | — | — | — | **Yes** | — | **Yes** (`NR51`) |
| NES (`cc65`) | **Yes** (`scroll`) | — | — | — | **Yes** (`PPUMASK`) | — | — | — | — |
| PC Engine (`cc65`) | **Yes** (`VDC`) | — | — | — | — | — | — | — | **Yes** (`PSG_PAN`) |
| WonderSwan / NGPC | **Yes** (Hooks) | — | — | — | — | — | **Yes** (Hooks) | — | **Yes** (WS hook) |
| 32/64-bit shared (`plat_console.c`) | State | State | State | Fallback | State | State | State | State | State |
| All other ports | Safe no-op | Safe no-op | Safe no-op | Fallback | Safe no-op | Safe no-op | Safe no-op | Safe no-op | Safe no-op |

## Verified Real-SDK Builds

The tech examples under `examples/tech/` have been compiled and validated with real toolchains across **14 platforms**:

- **Desktop:** `windows` (Raylib `.pcode`)
- **8-bit & handhelds:** `gb`, `gbc`, `nes`, `pce` (plus hooks prepared for `wswan` and `ngpc`)
- **16/32-bit native:** `snes` (Mode 0-7, Mode 7 matrix, HDMA ch 6, Color Math, Mosaic, Window, SPC700 reverb & stereo pan), `gba` (`OBJ_AFFINE` sprites + PPU), `genesis` (`HSCROLL_LINE`, Shadow/Highlight, Window), `ps1` (`POLY_F4`, `DR_TPAGE`, SPU reverb & stereo pan)
- **32/64-bit shared:** `n64` (`.z64`), `dreamcast` (`.elf`), `saturn` (`.cue`), `neogeo` (`.zip`), `jaguar` (`.cof`)
