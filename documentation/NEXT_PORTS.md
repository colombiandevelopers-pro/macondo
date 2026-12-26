# PS2, PSP, Xbox and Android native ports

These four targets share the native 320x240 RGB565 runtime in
`src/ports/{native,common}`. `macoc` translates the selected script to C with
`tools/native_aot.py`, `tools/make_console_assets.py` packages sprites, fonts
and Tiled maps, and `tools/make_console_audio.py` embeds mono PCM WAV. No
P-code interpreter or VM source is linked.

| Port | `--port` | Output | Video | Audio | Input | Save |
| --- | --- | --- | --- | --- | --- | --- |
| PlayStation 2 | `ps2` | `.iso` | gsKit CT16 texture | audsrv PCM (embedded IRX) | libpad | memory card |
| PlayStation Portable | `psp` | `.pbp` | GU 5551 texture | `sceAudio` PCM | `sceCtrl` | Memory Stick |
| Xbox | `xbox` | `.xbe` + `.iso` | nxdk SDL2 streaming texture | SDL2 queued PCM | SDL2 controller | `E:\UDATA` |
| Android | `android` | `.apk` | NativeActivity EGL/GLES2 | OpenSL ES | key/gamepad/touch | app-private file |

All four ports use the same AOT feature gates as the other console backends:
unused text, math, string, script-map, audio and array code is not compiled.
PS2, Xbox and Android also link with `-ffunction-sections -fdata-sections
-Wl,--gc-sections`; PSP compiles with function/data sections but links without
`-Wl,--gc-sections`, because pspdev 15.2.0 drops `.lib.ent`/`.rodata.sceNid`
and leaves `.sceStub.text` corrupted when garbage collection is enabled (the
first imported call then jumps to an invalid address in PPSSPP).
They also expose the desktop builtin set: arrays and `FUNCTION`/`call`,
scripted tilemaps, writable strings, per-playback audio control, TTF/OTF fonts
rasterized on the build host, `start_scroll`/`stop_scroll`, render information
(`get_render_mode`, `sprite_limit`, `culled_sprites`) and real
`benchmark_metrics` from the platform clock. OGG/MP3 sources are decoded on the
host like PS1/Dreamcast. The 320x240 canvas is centred (PS2/PSP), scaled 2x
(Xbox) or aspect-fitted (Android).

## Setup

```powershell
python tools/setup_next_ports.py
```

The script downloads pinned SDKs into `.toolchain` only:

- `.toolchain/ps2dev` — ps2dev v2.0.0 Windows build, gsKit, ps2sdk and the
  32-bit MSYS2 runtime DLLs omitted by the upstream archive.
- `.toolchain/pspdev` — pspdev-win 15.2.0 and its PSP libraries.
- `.toolchain/android-ndk-r30` and `.toolchain/android-sdk` (build-tools 36 and
  platform 36).
- `.toolchain/next/xbox/nxdk`, LLVM 18.1.8 and winflexbison.
- `.toolchain/next/xbox/tools/extract-xiso` — built from nxdk's BSD-licensed
  `extract-xiso` sources with the MinGW compiler. It creates xISO/xdvdfs images.
- `.toolchain/next/downloads` — cached archives and `inventory.json`.

Add the configuration keys printed by the script to `[common]` in
`maco.config`; the checked-in file already contains them.

## Build

```powershell
.\macoc.exe --port ps2 examples\beginner\platform8bitcolor\main.maco build\platform.iso
.\macoc.exe --port psp examples\beginner\platform8bitcolor\main.maco build\platform.pbp
.\macoc.exe --port xbox examples\beginner\platform8bitcolor\main.maco build\platform.xbe
.\macoc.exe --port android examples\beginner\platform8bitcolor\main.maco build\platform.apk
```

P-code only needs `macoc` and never an SDK:

```powershell
.\macoc.exe --port ps2 examples\beginner\platform8bitcolor\main.maco build\platform.pcode
```

PS2 `.iso` images are bootable CD-ROM/DVD ISO9660 discs containing `SYSTEM.CNF`,
`BOOT.ELF`, and external game resources under `ASSETS/` (`GRAPHICS.BIN`,
`AUDIO.BIN`, and any `VIDEO_<id>.BIN` streams loaded via `libcdvd`, never
embedded inside `BOOT.ELF`). They can be launched with standalone PCSX2 or a
homebrew-aware RetroArch core. Use **PCEE2** (`pcee2_libretro.dll`) for PS2
homebrew in RetroArch: LRPS2 (`pcsx2_libretro.dll`) can load the same content but
presents black frames (the PS2SDK `draw/cube` sample is black too), whereas
PCEE2 uses the modern PCSX2 Vulkan output path and renders both
`platform8bitcolor` and `sprite_showcase`. PCEE2 also expects the matching
PCSX2 `resources` directory in `system/pcsx2/resources` (the info file requires
it); the IDE defaults to PCEE2 and its RetroBat mapping uses standalone PCSX2.
`BOOT.ELF` embeds only the `audsrv.irx` IOP audio driver (not game assets), copied to
IOP RAM and started with `SifExecModuleBuffer()` after `sbv_patch_enable_lmb()`
enables `LOADFILE_F_MOD_BUF_LOAD` in `rom0:LOADFILE`. Audio works on real
hardware, ps2link, standalone PCSX2 and PCEE2 without a companion file,
`HostFs = true`, or a writable host filesystem. If the SBV patch is unavailable
the backend still falls back to `host:audsrv.irx`. PSP `.pbp` is a signed raw
EBOOT (no kernel exploit required) and runs from
`ms0:/PSP/GAME/<name>/EBOOT.PBP`. Xbox `.xbe` is an nxdk homebrew
executable (`default.xbe` renamed). Android `.apk` is a debug-signed
NativeActivity package for arm64-v8a (`minSdk 24`, `targetSdk 36`).

Every Xbox export also writes `<game>.iso` next to the `.xbe`. The image is an
xISO/xdvdfs disc with `default.xbe` at its root, packed by
`extract-xiso -m` so the media flags are not patched. xemu boots that `.iso`
and not a bare `.xbe`; the IDE's "run in emulator" option selects it
automatically when RetroBat uses xemu. xemu still needs its own base files
(`mcpx_1.0.bin`, a Complex BIOS/flash image, an EEPROM and an HDD image); those
are copyrighted and are not downloaded by this project. If the packer is
missing, `python tools/setup_next_ports.py` rebuilds it, or
`python tools/xbox_iso.py --check` reports its status.

## RetroArch firmware names

Copying a BIOS is not enough if the filename does not match the libretro core.
The Macondo IDE launches these systems through RetroArch and expects:

| System | Core | Files in RetroArch's `system` directory |
| --- | --- | --- |
| Nintendo DS | `noods_libretro.dll` (default), `melondsds_libretro.dll`, `melonds_libretro.dll`, `desmume_libretro.dll` | `bios7.bin`, `bios9.bin` and `firmware.bin` |
| PlayStation 2 | `pcee2_libretro.dll` (default), `pcsx2_libretro.dll` (LRPS2) | `pcsx2/bios/<bios>.bin` (any recognised 4 MiB dump) plus its matching `.NVM`/`.MEC`/`ROM1`/`ROM2` files; PCEE2 also needs `pcsx2/resources` |
| Xbox | xemu through RetroBat | `mcpx_1.0.bin`, a Complex BIOS/flash image, `eeprom.bin` and an `xbox_hdd.qcow2` HDD image |

`biosnds7.rom`/`biosnds9.rom` are the names used by the standalone DeSmuME
application, not by the libretro cores. If those are the only files present,
rename (or copy) them to `bios7.bin`/`bios9.bin` in the `system` folder used by
the DS core; melonDS DS also keeps `firmware.bin`, `dldi_sd_card.bin` and
`wfcsettings.bin` beside them.

> **Nintendo DS export status.** The NDS ROM boots, renders, plays audio and
> accepts input in both NooDS (the IDE default) and melonDS DS.  calico 1.2.0's
> IRQ-driven PXI path resets the console (VBlank alone works, but any PXI IRQ
> source fails), so the port replaces it with a **polled PXI** backend
> (`src/ports/nds/calico_pxi.c`) and services the FIFO from thread context.
> Audio uses calico's native sound driver (`src/ports/nds/calico_sound.c`) with
> a PCM16 ring pumped from the game loop at the hardware mixer rate (~32.7 kHz).
> The upstream post-1.2.0 `threadStart`/`threadPause` fix, a main stack moved
> out of DTCM (`__stacksize__ = 0x8000`) and 4 KiB IRQ/SVC stacks in main RAM
> are also compiled in.  libnds' `systemStartup()` enables a VBlank IRQ that
> stalls the calico game loop at the first vertical blank, so
> `maco_nds_early_init()` disables `IRQ_VBLANK`.  Presentation writes the
> 512x256 mode-5 BG3 bitmap directly: MVID video decodes 1:1 into the upper
> 256x192 region with a cached HUD overlay list, while the generic canvas path
> uses the 2D engine's affine scale (4:5) and DMA row upload.  NooDS leaves the
> ARM9 `EXMEMCNT` register unimplemented and supplies no `argv[0]`/DLDI volume,
> so `nitroFSInit()` cannot mount there; `src/ports/common/assets_stdio.c`
> falls back to direct slot-1 `B7` reads and parses the ROM's NitroFS FNT/FAT.
> Validated `video_with_sound` (256x192 @ 8 fps, 8 kHz IMA ADPCM): 120/600/1200
> frame captures match MVID frames 15/79/159 in NooDS and melonDS DS, the
> captured audio tracks the source at 1x (envelope correlation >0.999 past 19 s),
> and `tools/test_battery.py --ports nds` passes in NooDS.  See
> `src/ports/DEVKIT_PORTS.md` for the profile and fixes.
>
> **Saves work on the DLDI SD card.** melonDS patches the calico `.dldi`
> stub with its own `melonDLDI` driver and `fatInitDefault()` succeeds.
> Mounting at boot used to hang the render loop: the mount left interrupts
> enabled in `REG_IE` that calico's IRQ vector does not resume from on this
> port (the same stall as the VBlank IRQ). `storage.c` now mounts lazily on
> the first `save_var`/`restore_var` and restores `REG_IE` afterwards; the
> game writes `sd:/MCxxxxxxxx.SAV` with the shared MCS3 codec.
> `tools/test_console_save_persistence.py` checks two boots (1, then 2) in
> melonDS DS and restores the SD image afterwards. The small `-h 0x200` header is still
> required: with `-h 0x4000` melonDS tries to decrypt the secure area, fails,
> and never loads the ARM9 binary.
>
> **PS2 audio status.** Audio now works from the embedded IRX alone. The old
> `SifExecModuleBuffer()` failure was not a PCSX2 limitation: `rom0:LOADFILE`
> predates `LF_F_MOD_BUF_LOAD`, so it leaves the RPC result as the buffer
> pointer and returns without loading anything (module IDs like `0x49900` and a
> subsequent `audsrv_init()` hang). Calling `sbv_patch_enable_lmb()` after
> `sceSifInitRpc(0)` patches the IOP loadfile service; the backend then loads
> `rom0:LIBSD` and the embedded `audsrv.irx` and keeps `host:audsrv.irx` only as
> a fallback. The 2-second audio-init timeout also now uses
> `MSec2TimerBusClock(2000)` because `GetTimerSystemTime()` counts 147.456 MHz
> EE bus clocks (the old `576`-tick constant expired in 7.8 ms, racing the
> audio thread and leaving audio permanently disabled). Validated with the
> PCEE2 libretro core with `HostFs` disabled and no `audsrv.irx` beside the ELF:
> `platform8bitcolor` starts gameplay and captures non-silent stereo PCM
> (peak 1276).
>
> **PS2 black-screen cause (emulator core).** The gsKit CT16 texture path in
> `src/ports/ps2/backend.c` is fine: both `platform8bitcolor` and
> `sprite_showcase` render in standalone PCSX2 2.3.232 and in RetroArch with
> the PCEE2 core. The black screen came from selecting LRPS2
> (`pcsx2_libretro.dll`) in RetroArch, which negotiates an OpenGL hardware
> render context and returns black frames for ELF homebrew even for the stock
> PS2SDK cube sample. The IDE now prefers `pcee2_libretro.dll` and the RetroBat
> mapping uses standalone `pcsx2`. The headless probe works with PCEE2; its
> core option value must be the exact enum `Software (SW)` (the old
> `Software` string is rejected by the core and produces no video frames).
>
> **PSP export status.** Validated in PPSSPP standalone: the `<game>-psp.pbp`
> boots, renders the 320x240 canvas centred on the 480x272 screen and produces
> non-silent 44.1 kHz stereo PCM from its audio thread. Keep the PSP link
> without `-Wl,--gc-sections` (see above). The GU backend must call
> `sceGuEnable(GU_TEXTURE_2D)` or the canvas quad is drawn as a solid white
> rectangle, and `console_video_begin()` clears the staging texture with a
> single `memset` (a per-row `memset` loop relies on the imported call's return
> value and stalls under PPSSPP's HLE).

When a DS core is run by the headless `tools/run_libretro_frame.py` probe, its
video output may stay black because the core does not expose the DS framebuffer
to the probe; use the RetroArch window or the IDE launch for a visual check.
For PS2, use PCEE2 with the official RetroArch core info (`pcee2_libretro.dll`):

```powershell
python tools\run_libretro_frame.py C:\RetroArch-Win64\cores\pcee2_libretro.dll `
  build\platform.iso build\platform.ppm --system-dir C:\RetroArch-Win64\system --frames 300
```

The probe selects `pcsx2_renderer = "Software (SW)"` and should report
`640x512, non-black pixels ...` (the 320x240 PS2 canvas centred in the frame).
LRPS2 (`pcsx2_libretro.dll`) does not produce usable frames in this probe.

## Validation

```powershell
python -m unittest tools.test_next_ports -v
python tools/validate_next_ports.py
```

The validator compiles `examples/beginner/platform8bitcolor/main.maco` for all
four targets, checks P-code target IDs and AOT output, and cross-builds each
artifact when its SDK is installed. Reports and logs are written to
`build/exports/next-validation/`, including `report.json`.

## Limitations

- Experimental; physical hardware has not been certified.
- TTF/OTF fonts are rasterized on the build host into the shared 16x16 font
  atlas; no runtime font parser is linked.
- PCM WAV and host-decoded OGG/MP3 are embedded as PCM. Compressed data is not
  decoded on the console.
- Android builds one arm64-v8a ABI. Add more NDK targets if needed.
- Xbox uses SDL2 from nxdk and requires a MINGW64-compatible shell (Git for
  Windows) because the nxdk Makefile rejects the devkitPro MSYS2 shell.
- PS2/PSP output uses the system menu's exit path; there is no in-game quit
  dialog.
