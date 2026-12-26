# Native devkitPro ports: GameCube, Wii, NDS, 3DS and Switch

These five targets use the same native AOT runtime as the other console ports:
`tools/native_aot.py` emits C directly from the P-code, `src/ports/native/plat_console.c`
drives the event/game loop, and `src/ports/common/{raster,audio,save,text}.c`
provide the shared software rasterizer, PCM mixer, MCS3 save codec and diagnostic
font. No `vm.c`, `pcode_memory.c` or embedded P-code is linked.

## Outputs and backends

| Target | Output | Video | Audio | Save device |
| --- | --- | --- | --- | --- |
| GameCube | `.dol` | 320x240 RGB565 staging texture uploaded to GX and scaled by the GPU | AESND streaming callback at 48 kHz | GameCube memory card in a game-specific card directory, 2048-byte payload |
| Wii | `.dol` | Same GX staging texture path | AESND streaming callback at 48 kHz | `sd:/MCxxxxxxxx.SAV` through libfat |
| Nintendo DS | `.nds` | 320x240 BGR555 staging canvas scaled 4:5 or direct 1:1 256x192 indexed video on the mode-5 bitmap BG | calico native sound driver PCM16 ring (~16.4 kHz stream into the ~32.7 kHz mixer) | `sd:/MCxxxxxxxx.SAV` through libfat |
| Nintendo 3DS | `.3dsx` | 320x240 RGB565 staging canvas centred in the 400x240 BGR8 top framebuffer | libctru NDSP stereo PCM16 stream at 48 kHz | `sdmc:/MCxxxxxxxx.SAV` |
| Nintendo Switch | `.nro` | 320x240 RGB565 staging canvas nearest-neighbour scaled to the 1280x720 linear framebuffer | libnx `audout` stereo PCM16 stream at 48 kHz | `MCxxxxxxxx.SAV` next to the NRO |

The build uses the same per-game save identity as the other ports, so moving or
renaming the game source changes its save file. Save files are bounded by
`CONSOLE_SAVE_MAX` (2048 bytes) and use the shared MCS3 CRC-checked format.

## Requirements and setup

The tools and libraries live under `.toolchain/devkitPro`:

```powershell
python tools/setup_devkit_ports.py
python tools/setup_devkit_ports.py --install   # Windows: bundled devkitPro pacman
```

Required devkitPro packages: `gamecube-dev`, `wii-dev`, `nds-dev`, `3ds-dev`
and `switch-dev`. The script verifies the compilers (`devkitPPC`, `devkitARM`,
`devkitA64`), the libraries (`libogc`, `libnds`/`calico`, `libctru`, `libnx`)
and the packaging tools (`elf2dol`, `ndstool`, `3dsxtool`, `smdhtool`,
`elf2nro`, `nacptool`).

`maco.config` accepts explicit overrides for `devkitpro`, `devkitppc`,
`devkitarm`, `devkita64`, `libogc`, `libnds`, `libctru`, `libnx` and `calico`.

## Build

```powershell
.\macoc.exe --port gamecube examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit_gc.dol
.\macoc.exe --port wii       examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit_wii.dol
.\macoc.exe --port nds       examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.nds
.\macoc.exe --port 3ds       examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.3dsx
.\macoc.exe --port switch    examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.nro
```

The same targets exist in `Makefile`/`Makefile.windows` as `gamecube`, `wii`,
`nds`, `3ds` and `switch`. A `.pcode` output still compiles without any SDK.

## Implementation notes

- **Staging canvas:** all five backends ask the shared rasterizer for a 320x240
  RGB565 or BGR555 canvas. Sprites, tiles and text are clipped by the existing
  `console_raster_*` code; only `console_video_present()` is platform-specific.
- **Pre-encoded maps:** the host asset compiler emits the 640x240 native map
  image directly in RGB565 (GameCube/Wii/3DS/Switch) or BGR555 (NDS), so the
  per-frame map copy is a straight row copy into the staging buffer. Scripted
  cell edits convert the edited 16x16 tile into the staging format.
- **Trimming:** every object is compiled with `-ffunction-sections -fdata-sections`
  and linked with `--gc-sections`. The GameCube/Wii link uses libogc's
  `ogc.specs`/`rvl.specs`, NDS uses calico's `ds9-legacy.specs` (DS mode, not
  DSi-enhanced), 3DS uses `3dsx.specs` and Switch uses `switch.specs`.
- **NDS ROM header:** `ndstool` is invoked with `-h 0x200`. This leaves the
  ARM9 image outside the encrypted secure area (unit code 0x00), so emulators
  such as DeSmuME and melonDS can boot the ROM without a console BIOS dump or
  report `Decryption failed!`.
- **Optional features:** `MACO_ENABLE_*` flags only compile the runtime pieces
  the script uses (text, audio, fade, save, strings, math, script maps,
  background layers, arrays, random, scroll, benchmark and render info). The
  build caps arrays at 4096 cells and uses 64 entity slots, matching the other
  framebuffer consoles. TTF/OTF fonts are rasterized on the build host and use
  the same 16x16 atlas as PS1/Dreamcast; OGG/MP3 sources are decoded on the
  host. The desktop builtins `start_scroll`, `stop_scroll`, `set_render_mode`,
  `get_render_mode`, `sprite_limit`, `culled_sprites`, `benchmark_metrics` and
  per-playback audio control are implemented in the shared native runtime.
- **Audio callback:** GameCube/Wii register one AESND callback; NDS opens a
  manual maxmod stream and calls `mmStreamUpdate()` from the game loop; 3DS and
  Switch queue a small ring of PCM16 buffers that are refilled as they are
  released. The mixer resamples source WAVs to the output rate.
- **GX texture upload:** the 320x240 image lives in the top-left of a
  power-of-two 1024x256 RGB565 tile grid (see the Dolphin texture-cache fix
  below), and each 4x4 tile row is copied as aligned 8-byte blocks instead of
  sixteen per-pixel stores. GameCube/Wii call `GX_DrawDone()` before
  `GX_CopyDisp()` and `GX_Flush()` before flipping the VI buffer. PSP
  invalidates the GE texture cache with `sceGuTexFlush()` after rebinding the
  per-frame texture.
- **NDS present:** active MVID video writes its indexed 256x192 frame directly
  into the top-left mode-5 BG3 bitmap (VRAM banks A+B), overlaying only dirty
  HUD pixels from a cached list; the legacy/generic 320x240 BGR555 canvas is
  uploaded with 240 32-bit DMA row copies and displayed through the BG affine
  scale `0x140` (1.25 in 24.8 fixed point, exact 4:5 320x240 -> 256x192).
  `maco_nds_early_init()` disables the VBlank IRQ enabled by libnds
  `systemStartup()` (see the NDS render fix below); `console_video_present()`
  polls `REG_VCOUNT` to pace the game loop at 60 Hz without re-enabling it.
- **NDS external assets / NooDS:** `nitroFSInit()` succeeds in melonDS DS
  through `argv[0]`/DLDI. NooDS leaves ARM9 `EXMEMCNT` unimplemented and gives
  no `argv[0]`/DLDI volume, so `src/ports/common/assets_stdio.c` falls back to
  direct slot-1 `B7` card reads (block-rounded `CMD_READ`-style sector fetches)
  and parses the ROM NitroFS FNT/FAT with calico's `nitroromOpen`.
- **Input:** D-pad directions; A (or GameCube Z) = FIRE; B = ESC; START/Plus =
  ENTER. A also confirms (starts from the "PRESS START" title screen), so the
  usual action button is enough on every port. Wii also accepts the Wii Remote
  D-pad, A/2, B, Plus and Home.

## Wii/GameCube render fix: sprites frozen in Dolphin

**Symptom.** In Dolphin (standalone 2609b and the libretro core) with the
default texture cache accuracy, `sprite_showcase` and `platform8bitcolor` ran
at 60 fps (game logic, clock and audio advanced), but the picture stayed on the
first frame: sprites did not move or animate. The game state was verified live
with `SYS_Report` (`maco_p0` positions changed every frame; 30 frames took
500 ms) while the screen remained static. Raising the `SafeTextureCacheColorSamples`
test setting to `0` hid the problem, which pointed at Dolphin's texture cache
rather than the game runtime.

**Root cause.** The shared GameCube/Wii backend (`src/ports/gamecube/backend.c`,
also included by `src/ports/wii/backend.c`) redraws a 320x240 RGB565 canvas into
a GX streaming texture every frame. Dolphin decides whether a bound texture
changed by hashing only a sparse, evenly spaced subset of the texture's 8-byte
words (`Common::GetHash64` with 128 samples by default; 512 in medium mode; 0
means hash everything). With a 512x256 texture the sampled words all landed
inside the visible 320x240 region at fixed positions. A tiny sprite moving
between those positions left the sampled hash unchanged, so Dolphin reused the
stale decoded texture even though the CPU had flushed new pixels with
`DCFlushRange()` and called `GX_InvalidateTexAll()` + `GX_LoadTexObj()`. Real
GX hardware reloads from main memory after `GX_InvalidateTexAll()`, so the bug
manifested only in the emulator. The SDL examples shipped with the toolchains
(Switch `graphics/sdl2/sdl2-simple`, nxdk `samples/sdl`) redraw through
`SDL_RenderPresent()`/`SDL_UpdateTexture()` and do not exercise GX's texture
cache, so they do not hit this path.

**Fix.** The staging texture is now 1024x256 instead of 512x256. The visible
quad still samples only the top-left 320x240 region (`s_max = 320/1024`,
`t_max = 240/256`), and `upload_texture()` still copies only the 320x240
canvas. The right-hand padding of the first tile row (tile x >= 80, pixels
x >= 320, bytes outside the sampled quad) is XOR-flipped before the cache
flush. For both the default 128-sample and 512-sample hash modes, at least one
sampled word lies in that padding, so the sampled hash changes on every frame
and Dolphin re-decodes the complete image. The padding is never addressed by
the visible quad, so the rendered output on real GameCube/Wii hardware is
unchanged. Cost: the staging texture grows from 256 KiB to 512 KiB and the
per-frame `DCFlushRange()` covers 512 KiB.

**Verification (Dolphin 2609b, D3D11, single-core JIT, default
`SafeTextureCacheColorSamples = 128`):**

- `sprite_showcase` (Wii `.dol` and GameCube `.dol`): consecutive captures two
  seconds apart show the walker, coin, gem/star and enemy at different
  positions/animation frames.
- `platform8bitcolor` (Wii `.dol`): title screen renders the animated demo
  sprites; an auto-start copy of the example (same code with `game_state = 1`
  and the level spawned from `Controller.ON_CREATE`, used only because
  automated focus/keyboard injection is unavailable on the test desktop) shows
  the hero, walking blobs and spinning gems updating every frame.
- `build/exports/wii-dbg-*` and other scratch captures were removed after the
  check; the shipped sources contain no debug output.

If you prefer not to rebuild, the same fix can be applied in the emulator by
setting Dolphin's **Texture Cache Accuracy** to **Safe** (standalone:
`[Settings] SafeTextureCacheColorSamples = 0` in `GFX.ini`; libretro core
option `dolphin_texture_cache_accuracy = 0`). The engine-side fix is preferable
because the default emulator configuration works without per-user tweaks.

## NDS render fix: VBlank IRQ stall and slow software present

**Symptom.** In the headless melonDS DS probe (`tools/run_libretro_frame.py`
with the melonDS DS libretro core), both `sprite_showcase` and
`platform8bitcolor` froze after one or two presented frames: the present
counter stayed at 2 and captures at frames 60, 120, 300 and 600 were
byte-identical. With the stall worked around, the renderer still took about
27.1 ms per frame on `platform8bitcolor` (~36.9 fps average; ~25 fps during the
title fade) and 13.8 ms per frame on `sprite_showcase` (~72 fps). A hardware
timer profile of `platform8bitcolor` showed the cost breakdown: software
320x240 -> 256x192 scaler 9.17 ms, transparent parallax strips 8.47 ms, map
copy 4.40 ms, staging clear 2.29 ms, fade overlay up to ~12 ms on fade frames
(1.0 ms average over the whole run), audio pump 0.92 ms, sprites/text under
1 ms.

**Root causes.**

1. **VBlank IRQ stall.** The ROM links libnds helpers (`videoSetMode`,
   `bgInit`, `scanKeys`, ...) whose weak `systemStartup()` sets
   `REG_IE |= IRQ_VBLANK` and restores `REG_IME = 1`. The port uses calico's
   polled PXI path (`src/ports/nds/calico_pxi.c`), never registers a VBlank
   callback and does not wait on VBlank. On calico's IRQ vector the first
   vertical blank after boot never resumes the main loop; instrumentation
   placed in the frame loop stopped at varying points (present, audio mix,
   map copy) while the emulated CPU kept running.
2. **Software-only presentation and rasterization.** The old `present` loop
   scaled 320x240 to 256x192 per pixel and wrote 98 KiB to VRAM through the
   ARM9's uncached VRAM path every frame. The shared BGR555 raster path tested
   every pixel of the 320x56 sky strips even though they are ~98% transparent
   (only 397 + 326 + 1304 opaque pixels per strip). The NDS also cleared the
   whole 153.6 KiB staging canvas immediately before `draw_map()` overwrote
   all of it with the opaque 640x240 pre-rendered map. Finally, the fade
   overlay tested all eight bits per 8-pixel block on every row. The ARM9 has
   only a 4 KiB write-allocate D-cache, so these full-screen passes are
   memory-bandwidth bound.

**SDL examples check.** The bundled devkitPro SDL2 example is Switch-only
(`examples/switch/graphics/sdl2/sdl2-simple`) and the nxdk samples include
`nxdk/samples/sdl`; the installed NDS toolchain has no SDL library or NDS SDL
example. Those samples present through `SDL_RenderPresent()` with the SDL
vsync path and never use libnds `systemStartup()`/calico's IRQ vector, so they
neither reproduce the NDS VBlank stall nor offer an NDS presentation shortcut.
The NDS fixes therefore live in the Macondo backend/runtime.

**Fix.**

- `src/ports/nds/backend.c`: `maco_nds_early_init()` calls
  `irqDisable(IRQ_VBLANK)` before the first frame. The port already polls input
  and PXI, so no VBlank interrupt is needed.
- `src/ports/nds/backend.c`: presentation now uses a 512x256 16-bit mode-5 BG3
  bitmap in VRAM banks A+B with the affine scale set to `0x140` (1.25 =
  320/256 = 240/192, centred at 0,0). `console_video_present()` calls
  `armDCacheFlushAll()` (the cache is only 4 KiB) and copies each 640-byte row
  to the 512-pixel-stride VRAM bitmap with 32-bit DMA. The 2D engine performs
  the 4:5 scale in hardware; static title-screen pixels are identical to the
  former software scaler (0 differing pixels outside the moving sprites).
- `src/ports/common/raster.c`: the BGR555 encode is now a direct bit
  permutation, and the unflipped BGR555 row blit scans aligned 32-bit pairs
  and 8-pixel groups, skipping transparent runs without a per-pixel branch.
  Parallax dropped from 8.47 ms to 3.91 ms per frame.
- `src/ports/native/plat_console.c`: on NDS the staging clear is skipped when
  an opaque 640x240 native map will cover the complete canvas; the ordered
  fade row loops iterate only set mask bits and fill fully covered rows with
  32-bit stores. Overlay average dropped from 1.0 ms to 0.23 ms and fade
  frames no longer drop below ~60 fps.

**Verification (melonDS DS libretro core, `tools/run_libretro_frame.py`,
`--system-dir build/nds-sysdir`; 600-emulated-frame runs):**

- `sprite_showcase`: present counter 1250 (125.0 fps before the frame pacing
  fix below), captures at frames 5/20/60/120 all differ, no frame stalls.
- `platform8bitcolor`: title present counter 698 (69.8 fps average including
  the fade; 60.0 fps over the first 60 frames) and gameplay after `START`
  (injected at frames 20-24) 702 (70.2 fps), captures at frames 120/240/360/480
  all differ, title static region matches the old software scaler exactly, and
  the captured PCM WAV has audio peak 11881 (non-silent).
- Stage profile after the fix: platform total 14.09 ms/frame (clear 0 ms,
  map 4.38 ms, parallax 3.91 ms, present 3.79 ms, audio 0.92 ms, sprites/text
  under 1 ms); `sprite_showcase` total 7.94 ms/frame (present 3.80 ms,
  clear 2.29 ms, sprites 0.88 ms, audio 0.76 ms).
- These checks use the melonDS DS libretro core only; physical DS hardware
  still needs external validation.

## NDS frame pacing and diagnostic text fix

**Symptom.** `sprite_showcase` ran roughly twice as fast as intended on the NDS
port: the present counter reached 1250 over 600 emulated frames (~125 fps) and
animations (walk cycle, enemy patrol, coin spin) advanced about two game steps
per 60 Hz LCD refresh. Diagnostic text was also hard to read: `"SPRITE LAB"`
rendered as something close to `"SPRITF I AR"` because several glyph rows and
columns disappeared.

**Root causes.**

1. **No frame pacing.** `console_video_present()` uploaded the canvas and
   returned immediately, with no wait for VBlank or VCOUNT. On the 67 MHz ARM9
   the game loop ran at its own rendering speed (~125 iterations/s) while the
   LCD still refreshed at 60 Hz.
2. **Sub-pixel strokes dropped by the 4:5 hardware scale.** The shared 5x7
   diagnostic font was drawn as 8x8 cells in the 320x240 staging canvas, then
   the mode-5 BG affine matrix sampled source pixels on a 5:4 grid (output
   pixel `o` samples source coordinate `o + o/4`). Source rows/columns with
   coordinate `== 4 (mod 5)` were never sampled, deleting thin strokes from
   glyphs (for `"SPRITE LAB"` at y=8 rows 9 and 14, i.e. glyph rows 1 and 6,
   were skipped).

**Fix.**

- `src/ports/nds/backend.c`: `console_video_present()` now waits for VBlank by
  polling `REG_VCOUNT` (if already in VBlank, wait for it to end, then wait
  for the next VBlank start). This paces the loop at 60 Hz without enabling
  the VBlank IRQ that stalls calico's IRQ path. `console_clock()` remains the
  60 Hz frame counter.
- `src/ports/common/text.c`: under `MACONDO_NATIVE_NDS`, diagnostic text is
  rendered directly on the native 256x192 output grid. Each 5x7 glyph pixel is
  mapped to the exact source staging pixel the 2D engine will sample
  (`x + x/4`, `y + y/4`), while the 8-pixel source advance is preserved so text
  stays within existing layouts.

**Verification (melonDS DS libretro core, `tools/run_libretro_frame.py`,
`--system-dir build/nds-sysdir`, 600-emulated-frame runs):**

- `sprite_showcase`: enemy sprite moves exactly one source unit per emulated
  frame (frames 60 and 61 differ by one pixel on the 256x192 top screen), so
  game logic advances at 60 Hz; 600-frame run completes without stalls and the
  captured WAV is non-silent (peak 19175).
- `sprite_showcase` text: `"SPRITE LAB"` and `"0"` render as crisp 5x7 glyphs
  (7 visible glyph rows instead of the previous 5 clipped rows).
- `platform8bitcolor`: title and post-START gameplay runs complete 600 emulated
  frames without stalls; `"PLATFORM 8BIT"`, `"PRESS START"`, `"SCORE"` and
  `"HI"` are crisp and retain their original positions; audio peak 10774.

## Validation status

The five outputs are cross-built and validated for container headers, entry
points and the absence of VM/P-code markers. `video_with_sound` on NDS was
verified in NooDS and melonDS DS at 120/600/1200 frames (MVID frames 15/79/159;
1x audio envelope match >0.999), and `tools/test_battery.py --ports nds` passes
in NooDS. Dolphin emulator rendering was
verified for the Wii `sprite_showcase` and `platform8bitcolor` examples and for
the GameCube `sprite_showcase` target, and melonDS DS rendering was verified
for the NDS `sprite_showcase` and `platform8bitcolor` examples (see above).
They have not been physically hardware-tested; real-console rendering, audio
and save/reload remain external validation tasks. The DS ARM7 stub and
NDS/RVL link maps come from the installed devkitPro/calico packages.
