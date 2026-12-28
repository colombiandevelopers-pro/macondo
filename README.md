# Macondo Game Engine

Copyright (C) 2021 Colombian Developers

This is free software: you may redistribute and/or modify it under version 2 of the GNU General Public License, published by the Free Software Foundation.

Macondo is a retro game engine for multiple platforms. It generates games that are **100% native and optimized for the target console**, ships with example games and getting-started documentation, is compatible with most open-source development SDKs, and lets you test the games you create directly in an emulator. You write a readable `.maco` script; Macondo compiles it, packages the resources, translates the events to native C and links the result with each console SDK. Native exports contain **no P-code and no virtual machine**.

The complete English guide, including the function matrix, per-platform limits, SDK and emulator setup, FAQ and glossary, is in **[documentation/macondo.html](documentation/macondo.html)**.

## Beginner quick start

New to Macondo? Follow these six steps in order. Steps 0–1 are done once, step 2 is only needed to rebuild the engine or export to consoles, and steps 3–5 get the included examples running.

### 0. Install Python

- Download **Python 3.9 or newer** from <https://www.python.org/downloads/>. On Windows, enable **Add python.exe to PATH** (or install the Python launcher).
- Verify the installation:

  ```powershell
  python --version
  py -3 --version
  ```

- `IDE\setup.bat` uses **Python 3.13**. With the Python Install Manager run `py install 3.13`, or install 3.13 from python.org.

### 1. Download the Macondo repository

- Clone the repository or download the ZIP from <https://github.com/colombiandevelopers-pro/macondo>:

  ```powershell
  git clone https://github.com/colombiandevelopers-pro/macondo.git
  cd macondo
  ```

- Extract it to a **short path without spaces** (SGDK and PVSnesLib reject spaces).
- Windows builds already include `macoc.exe`, `macorun.exe` and `raylib.dll` in the repository root.

### 2. Download the toolchain

- `.toolchain/` is git-ignored and is **not** part of a fresh clone. Desktop P-code tests with the bundled Windows `macoc.exe`/`macorun.exe` do not require a console SDK.
- To rebuild `macoc`/`macorun` on Windows, install **MinGW-w64 GCC** and **Raylib 5.5** under `.toolchain`; see [Dependencies](documentation/macondo.html#dependencias).
- To export to console targets, download only the SDKs you need into `.toolchain` from the repository root:
  - **8-bit targets** (GB/GBC/SMS/GG/SG-1000/ColecoVision, NES, PC Engine, MSX, Atari 8-bit/5200/7800, Lynx, C64, VIC-20, Apple II, BBC Micro): `python tools/setup_8bit_windows.py` (GBDK-2020, cc65 and neslib).
  - **Dreamcast, Saturn, N64, Jaguar, Neo Geo and other experimental console sources:** `python tools/bootstrap_console_sdks.py --n64-windows-toolchain`, then `python tools/fetch_native_console_sdks.py`, `python tools/setup_n64_sdk.py` or `python tools/setup_dreamcast_sdk.py` as needed.
  - **Neo Geo Pocket Color:** `python tools/setup_ngpc_windows.py`.
  - **ZX Spectrum, Amstrad CPC and Apple II:** `python tools/setup_wave2_windows.py`.
  - **MS-DOS, PortMaster and WebAssembly:** `python tools/setup_msdos_windows.py`, `python tools/setup_portmaster_windows.py`, `python tools/setup_wasm_windows.py`.
  - **GameCube, Wii, NDS, 3DS and Switch:** `python tools/setup_devkit_ports.py --install`.
  - **PS2, PSP, Xbox and Android:** `python tools/setup_next_ports.py`.
- **GBA** (devkitARM + libtonc), **Genesis** (SGDK + Java 11+), **SNES** (PVSnesLib) and **PS1** (PSn00bSDK + CMake/Ninja) use the downloadable packages listed in [Dependencies](documentation/macondo.html#dependencias).
- Optional emulator cores can be fetched with `python tools/fetch_console_emulators.py`; RetroArch/RetroBat paths are configured in step 3.

### 3. Set up `maco.config`

- Open `maco.config` in the repository root. `macoc` looks for it next to the executable, and relative paths resolve from that file, so keep it beside `macoc.exe`.
- Set at least your Python interpreter in the active host section (`[windows]`, `[linux]` or `[macos]`), and keep `runtime_windows = macorun.exe` for desktop builds:

  ```ini
  [windows]
  python = C:/Users/you/AppData/Local/Programs/Python/Python313/python.exe
  runtime_windows = macorun.exe
  ```

- The checked-in Windows paths are examples from the development machine. Update any tool or SDK path that does not exist on yours. Do not quote values.
- Let the doctor diagnose and safely repair paths, including the IDE settings:

  ```powershell
  .\maco-doctor.bat
  .\maco-doctor.bat --fix
  ```

  On Linux/macOS use `python3 tools/maco_doctor.py` and `python3 tools/maco_doctor.py --fix`.

### 4. Open the editor with `IDE\run.bat`

- From the repository root, run the one-time setup if you are not using the packaged IDE (requires Python 3.13), then launch the editor:

  ```powershell
  .\IDE\setup.bat
  .\IDE\run.bat
  ```

- `IDE\run.bat` starts the packaged `IDE\dist\MacondoIDE\MacondoIDE.exe` when present, or the source environment `.venv` created by `setup.bat`.
- In the IDE, open the `examples` folder, double-click a `.maco` script and press `F5` to compile and run on desktop, or `F7` to compile only. If tool paths differ, adjust them in **Macondo > Settings** (or run `maco-doctor.bat --fix`).

### 5. Test an included example

- Compile and run one of the bundled games from the repository root:

  ```powershell
  .\macoc.exe examples\beginner\ship\main.maco build\ship.pcode
  .\macorun.exe build\ship.pcode
  ```

- Other good examples to try:
  - `examples\beginner\platform\platform_game.maco` — platformer with menu, HUD and tilemap.
  - `examples\beginner\platform8bitcolor\main.maco` — colour penguin platformer used by the native console ports.
  - `examples\beginner\sprite_showcase\main.maco` — sprite and animation showcase.
  - `examples\medium\platform\platform_game.maco` — larger reference demo with a Tiled map.
  - `examples\test\benchmark\main.maco` — performance benchmark.
- Export an example to a console once its SDK is installed (the output extension selects the format):

  ```powershell
  .\macoc.exe --port gba examples\beginner\platform8bitcolor\main.maco build\penguin.gba
  .\macoc.exe --port snes examples\medium\platform\platform_game.maco build\platform.sfc
  .\macoc.exe --port genesis examples\beginner\platform8bitcolor\main.maco build\penguin.bin
  .\macoc.exe --port ps1 examples\medium\platform\platform_game.maco build\platform.cue
  ```

## Community and support

Macondo has a Discord server for **questions, news and bug reports**: <https://discord.gg/wg8GFz2EU>. Join to ask for help, follow engine updates and report issues with the compiler, runtime, IDE or any console export. When reporting a bug, include the target platform, the `macoc` command you ran, the script or a minimal reproduction, and the full compiler output.

## What Macondo does

- **One script, many targets.** Desktop, 8-bit, 16-bit, 32-bit, disc-based consoles and portables share the same language. `#if` branches adapt assets and functions without duplicating the game.
- **Native AOT export.** `WORLD`, `ON_CREATE` and `ON_UPDATE` are translated into native C, one function per event. The console SDK produces the assembler and the linker builds the final ROM, disc or executable.
- **Pay only for what you use.** The exporter scans the P-code and enables only the features the game calls: text, integer math, strings, editable maps, audio, fades and saves. Sine and `atan2` lookup tables are emitted only when the script uses trigonometry.
- **Asset pipeline.** BMP/PNG sprites, TTF/OTF fonts, Tiled maps, WAV/OGG/MP3 audio where supported, and native `.m8t` tones. Budgets are validated before the final image is written.
- **Game runtime.** Entities and fixed pools, collision, HUD and text, dynamic sprite drawing, font and text-color selection, entity positioning, menus, backgrounds, parallax and scrolling, scripted tilemaps, fades, game-over transitions, per-playback audio control, benchmark metrics and persistent variables.
- **Target profiles.** The IDE's *Test profile* selector runs the game on the PC with the limits of a console (entities, arrays, view, camera, missing features), `tools/maco_check.py` translates it for any console without SDKs, and `tools/test_profile_parity.py` compares the desktop VM with the native console core frame by frame. Scripts can adapt with `MACONDO_8BIT`…`MACONDO_64BIT`, `MACONDO_MAX_ENTITIES` and `free_entities()`. See [documentation/TARGET_PROFILES.md](documentation/TARGET_PROFILES.md).
- **Tooling.** The Macondo IDE provides file browsing, syntax highlighting, find/replace (also across a directory), compilation, execution, per-platform export, image/audio viewers, emulator launch and session recovery. The cross-platform `maco_doctor.py` tool diagnoses configuration, host binaries, SDKs and IDE paths after moving the installation. Test suites cover the language, AOT translation, portability, consoles, emulators and `.m8t` tools; helper scripts include `pcode_disasm.py`, `check_console_rom.py`, `validate_console_ports.py`, `validate_next_ports.py` and `build_portable_examples.py`.
- **Free original content.** Playable examples plus a bank of 50 chiptune music tracks and 50 effects that can be used without attribution in Macondo projects.
- **Open-source SDKs.** GBDK-2020, cc65, neslib, SGDK, PVSnesLib, devkitARM/libtonc, PSn00bSDK, KallistiOS, libyaul, libdragon, jaguar-sdk, ngdevkit, NgpCraft, z88dk, libws, Raylib and others.

## Quick start

Compile P-code and run it on desktop (Raylib required):

```powershell
gcc -O2 -std=c99 src/compiler/main_compiler.c src/compiler/preprocessor.c src/compiler/compiler.c -o macoc.exe
gcc -O2 -std=c99 src/vm/main_runtime.c src/vm/vm.c src/hal/hal_raylib.c -I.toolchain/raylib/raylib-5.5_win64_mingw-w64/include -o macorun.exe -L.toolchain/raylib/raylib-5.5_win64_mingw-w64/lib -lraylib -lopengl32 -lgdi32 -lwinmm
.\macoc.exe examples/medium/platform/platform_game.maco build/platform.pcode
.\macorun.exe build/platform.pcode
```

Export the same script to a console:

```powershell
.\macoc.exe --port gba examples/beginner/platform8bit/main.maco build/platform.gba
.\macoc.exe --port snes examples/medium/platform/platform_game.maco build/platform.sfc
.\macoc.exe --port ps1 examples/medium/platform/platform_game.maco build/platform.cue
.\macoc.exe --port genesis examples/beginner/platform8bit/main.maco build/platform.bin
```

The output extension selects the format. Only desktop targets (`windows`, `linux`, `macos`) generate `.pcode` (for `macorun`, no console SDK required); console exports generate their native ROM, disc image, or executable formats. See [Building on Windows](#building-on-windows-with-mingw-w64-and-raylib) for Makefile and host notes.

## Platforms and limits at a glance

Entity counts are the AOT profiles used by the repository; the exporter prints the exact budget for each build. The full matrix is in [Functions supported by platform](documentation/macondo.html#matriz) and the per-platform notes are in [Detailed limits](documentation/macondo.html#limites).

| Platform | `--port` | Output | Entities | Status | Main limits and devices |
| --- | --- | --- | ---: | --- | --- |
| Windows / Linux / macOS | `windows`, `linux`, `macos` | `.pcode`, executable | 32767 (VM) | Stable | Free view; WAV/OGG/MP3/M8T; `.sav` file |
| MS-DOS | `msdos`, `dos` | `.exe` | 64 | Experimental | DJGPP + Allegro 4; 320×240 RGB565 (8bpp fallback), 22 kHz PCM, `.SAV` 8.3 file |
| PortMaster | `portmaster` | `.zip` | 64 | Experimental | aarch64 glibc 2.31, SDL2/GLES2, dynamic scaling, queued 22 kHz PCM, `saves/*.SAV` |
| WebAssembly | `wasm`, `web`, `emscripten` | `.html` | 64 | Experimental | Emscripten + SDL2 self-contained HTML5 canvas, WebAudio PCM, `localStorage` saves |
| GameCube | `gamecube`, `gc`, `ngc` | `.dol` | 64 | Experimental | devkitPPC/libogc GX 320×240 texture, AESND 48 kHz PCM, memory card 2048 B |
| Wii | `wii` | `.dol` | 64 | Experimental | devkitPPC/libogc GX 320×240 texture, AESND 48 kHz PCM, `sd:/` 2048 B saves |
| Nintendo DS | `nds`, `ds` | `.nds` | 64 | Experimental | devkitARM/libnds + calico, 320×240 → 256×192 mode-5 bitmap, maxmod PCM, saves disabled (RAM only) |
| Nintendo 3DS | `3ds`, `3dsx` | `.3dsx` | 64 | Experimental | devkitARM/libctru, 320×240 canvas on top screen, NDSP 48 kHz PCM, `sdmc:/` 2048 B saves |
| Nintendo Switch | `switch`, `nx` | `.nro` | 64 | Experimental | devkitA64/libnx, 320×240 scaled to 720p, audout 48 kHz PCM, 2048 B save next to NRO |
| Game Boy Advance | `gba` | `.gba` | 32 | Native | 240×160 view, 640×240 world, 32 MiB ROM, `.m8t`, SRAM saves |
| Sega Genesis / Mega Drive | `genesis` | `.bin` | 8 | Native | 320×224, hardware `.m8t`, RAM saves |
| Super Nintendo | `snes` | `.sfc` | 32 | Native | Static Tiled level, BG text, WAV/M8T to BRR, RAM saves |
| PlayStation | `ps1` | `.cue` / `.bin` | 80 | Native | CD streaming, VRAM/SPU limits, ADPCM audio, synchronous CD reads |
| PlayStation 2 | `ps2` | `.iso` | 64 | Experimental | Bootable CD/DVD ISO9660 with external `ASSETS/` (`GRAPHICS.BIN`, `AUDIO.BIN`, `VIDEO_*.BIN`), gsKit 320×240, audsrv PCM (embedded IRX driver in `BOOT.ELF`), libpad, memory-card saves |
| PlayStation Portable | `psp` | `.pbp` | 64 | Experimental | GU 320×240 centred on 480×272, sceAudio PCM, controller input, Memory Stick saves |
| Xbox | `xbox` | `.xbe` + `.iso` | 64 | Experimental | nxdk/SDL2, 640×480 output, queued PCM, controller input, `E:\UDATA` saves; xemu boots the companion `.iso` |
| Android | `android`, `apk` | `.apk` | 64 | Experimental | NativeActivity, EGL/GLES2, OpenSL ES, key/gamepad/touch input, arm64-v8a debug APK, app-private saves |
| Dreamcast | `dreamcast` | `.elf`, `.cdi` | 32 | Experimental | 320×240, 8 PCM voices, VMU 2048 B |
| Saturn | `saturn` | `.cue` / `.iso` | 16 | Experimental | 320×240, 8 PCM voices, BRAM 2048 B; ISO contains external `ASSETS/` (`GRAPHICS.BIN`, `AUDIO.BIN`) and video files outside `A.BIN` |
| Nintendo 64 | `n64` | `.z64`, `.elf` | 16 | Experimental | 320×240, 8 PCM voices, EEPROM 512 B |
| Atari Jaguar | `jaguar` | `.cof` | 32 | Experimental | 320×240, `.m8t` synthesis, EEPROM 128 B (AOT keeps records in RAM) |
| Neo Geo AES/MVS | `neogeo` | `.zip` + XML | 16 | Experimental | 320×224, ADPCM-A + Z80, BRAM 512 B, MAME software-list XML |
| 8-bit AOT family | `gb`, `gbc`, `nes`, `sms`, `gg`, `pce`, `sg1000`, `coleco`, `msx`, `atari8`, `atari5200`, `lynx`, `c64`, `wswan`, `zx`, `cpc`, `apple2`, `bbc`, `vic20`, `atari7800`, `ngpc` | `.gb`, `.gbc`, `.nes`, `.sms`, `.gg`, `.pce`, `.sg`, `.col`, `.rom`, `.xex`, `.a52`, `.lnx`, `.prg`, `.ws`, `.tap`, `.dsk`, `.ssd`, `.a78`, `.ngc` | 8 | Experimental | 16×16 sprites; GB/GBC/NGPC need three opaque colours + transparency per 8×8 tile; `.m8t`; saves are RAM-only unless the media provides battery |
| Nano family | `atari2600`, `vectrex`, `intv`, `vsmile`, `gamecom` | `.a26`, `.vec`, `.int`, `.bin`, `.bin` | 2 / 8 / 4 / 8 / 8 | Experimental | Tiny instruction subset, no new math, strings, maps or saving; `vsmile` (u'nSP) and `gamecom` (SM8521) add hardware sprites, 8×8 font text and `.m8t` square-wave music/SFX |
| Phase 1–2 AOT / ARM / 68000 | `neogeocd`, `segacd`, `atarist`, `sega32x`, `ngage`, `vita`, `vb`, `playdate`, `gw_stm32` | `.cue`, `.cue`, `.st`, `.32x`, `.sis`, `.vpk`, `.vb`, `.pdx`, `.bin` | 64 / 32 (vb) | Experimental (PoC) | Native AOT + asset deduplication; `sega32x` wraps the Genesis 68k runtime (sprites, Tiled scroll, text, audio) in a `.32x` ROM; `vita` runs a native ARMv7-A SceDisplay/SceCtrl/SceAudioOut `.vpk` runtime via VitaSDK, `playdate` uses the Playdate SDK C API, `ngage` runs a native ARMv4T Symbian 6.1 EKA1 E32/SIS old-format runtime (176x208 RGB444 HAL framebuffer, Windowserver IPC input; video/input validated in EKA2L1 Qt, no EKA1 audio yet), and `gw_stm32` emits a native Cortex-M7 STM32H7B0 firmware `.bin` (raw internal-flash vector table/startup, DTCM data/bss, LTDC 320x240 RGB565 framebuffer in AXI SRAM, PLL3R 6 MHz, active-low GPIO input, compact tilemap cache; video/input validated in GWemu, audio still stub); `vb` runs a native V810 runtime (32 entities, Tiled maps, text, fades, VSU tone audio, RAM-only saves) and `neogeocd`/`segacd`/`atarist` emit bootable images |
| Phase 3–5 R&D PoC | `pokemini`, `coco`, `x68000`, `amiga`, `ps3`, `xbox360`, `pc88`, `fmtowns`, `cdi`, `pcfx`, `3do`, `ti99`, `astrocade`, `loopy`, `channelf`, `odyssey2` | `.min`, `.ccc`, `.xdf`, `.adf`, `.self`, `.xex`, `.d88`, `.iso`, `.cue`, `.cue`, `.iso`, `.bin`, `.bin`, `.bin`, `.bin`, `.bin` | 32 (native runtimes) / — | Experimental (PoC) | Bootable ROMs, floppies, discs and executables (`naken_asm`, `z88dk`, `djgpp`, `devkitARM`, `v810-gcc`, `clang`/`ld.lld`). Native AOT runtimes cover `pokemini`, `coco`, `x68000`, `amiga`, `ps3`, `xbox360`, `pc88`, `fmtowns`, `cdi`, `pcfx`, `3do`, `ti99`, `astrocade`, `loopy`, `channelf` and `odyssey2` (32 entities, Tiled maps, text, sprites, fades, input and native tone/PSG/PCM audio); `ti99` uses a 16 KiB paged TMS9900 cartridge with TMS9918A Graphics II and SN94624 audio, `channelf`/`odyssey2` use static zero-stack direct-asm F8/8048 backends (`.f8`/`.8048` via `naken_asm`), and `xbox360` emits real XEX2 titles via open-source `xsdk` with VdSwap fallback for Xenia Edge — building **natively on Windows via LLVM (`clang.exe` + `ld.lld.exe` + `elf2xex.py`) without Docker** (Docker kept only as optional fallback) |
| Level 1 (compact handhelds / MCUs) | `svision`, `arduboy`, `pockstat`, `vmu` | `.sv`, `.hex`, `.gme`, `.vms` | 8 | Experimental | `svision` (cc65 65C02, 160×160 2bpp, XPOS scroll); `arduboy` (avr-gcc ATmega32u4, 128×64 1-bit OLED, Timer3 piezo); `pockstat` (devkitARM ARM7TDMI, 32×32 1-bit, flash saves via `SWI 03h`); `vmu` (direct P-code → LC86K asm, 48×32 1-bit, 10 Hz tick) |
| Level 2 (8-bit home micros & clones) | `megaduck`, `plus4`, `oric`, `x16`, `dragon`, `thomson`, `uzebox` | `.bin`, `.prg`, `.tap`, `.prg`, `.cas`, `.k7`, `.uze` | 8 (16 on `x16`) | Experimental | `megaduck` (GBDK `-msm83:duck`, 160×144 4-shade); `plus4` (cc65 TED 64 KiB, 121-colour hires chars); `oric` (cc65 atmos, 240×200 HIRES serial attrs, AY-3-8912); `x16` (cc65 cx16 VERA, 320×240 4bpp hardware scroll/sprites); `dragon` (CMOC 6809, PMODE 4 256×192, 6-bit DAC); `thomson` (CMOC MO5 6809, 320×200 16-colour); `uzebox` (avr-gcc ATmega644, custom video/sound kernel, 224×208) |
| Level 3 (expanded 8/16-bit variants) | `pico`, `c128`, `msx2`, `samcoupe`, `x1`, `zxnext`, `mega65` | `.bin`, `.prg`, `.rom`, `.mgt`, `.d88`, `.nex`, `.prg` | 8 / 32 (`pico`) | Experimental | `pico` (SGDK 68000, `"SEGA PICO"` cart, PSG audio); `c128` (cc65 8502 2 MHz border, VIC-IIe/SID); `msx2` (V9938 SCREEN 4, sprite mode 2); `samcoupe` (z88dk Z80B 6 MHz, SAA1099); `x1` (z88dk Z80A 4 MHz, CRTC scroll, PSG); `zxnext` (z88dk 28 MHz NextReg, AY); `mega65` (C64 mode at 40.5 MHz, VIC-II/SID) |
| Level 4 (32/16-bit micros & handhelds) | `cd32`, `archimedes`, `gp32`, `pc98` | `.iso`, `.img`, `.fxe`, `.hdm` | 32 | Experimental | `cd32` (68EC020 Amiga runtime, bootable ISO9660, Akiko DMA off, CD32 pad); `archimedes` (Norcroft ARM, RISC OS Mode 9 320×256 16c, Sound_Control); `gp32` (devkitARM ARM920T, `.fxe` + open boot ROM for MAME, IIS PWM audio); `pc98` (DJGPP 32-bit, 2HD `.hdm`, 640×400 16c GVRAM, OPN SSG) |
| Level 5 (experimental / custom emulators) | `supracan`, `pippin` | `.bin`, `.iso` | 32 | Experimental | `supracan` (SGDK 68000, UM6618 hardware scroll/sprites + UM6619 PCM, validated in bundled `acanemu`); `pippin` (devkitPPC PowerPC 603 bare image on an HFS CD booted by Macondo's own boot blocks, no Mac OS files; AppleJack ADB pad, AWACS DMA sound, validated in DingusPPC with the Kinka ROM). `vsmile` and `gamecom` are in the Nano family above |

The 8-bit AOT family includes native code generation through GBDK-2020, cc65, z88dk, libws and NgpCraft; SNES and PS1 are native targets, while GB, NES, GBC, SMS, GG, PCE, SG-1000, ColecoVision, MSX, Atari 8-bit/5200, Lynx, C64, WonderSwan, ZX, CPC, Apple II, BBC, VIC-20, Atari 7800, NGPC and the Nano systems remain experimental and are not certified on physical hardware. PS2, PSP, Xbox and Android use the shared native RGB565 runtime (on Windows, `xbox` builds with `.toolchain/devkitPro/msys2` + `MSYSTEM=MINGW64` and MSYS2 `make.exe` — no Git for Windows Bash required); see [NEXT_PORTS.md](documentation/NEXT_PORTS.md). Dreamcast, Saturn, N64, Jaguar and Neo Geo are also experimental. Phase 1–5 add 25 experimental PoC targets (`neogeocd`, `segacd`, `atarist`, `sega32x`, `ngage`, `vita`, `vb`, `playdate`, `gw_stm32`, `pokemini`, `coco`, `x68000`, `amiga`, `ps3`, `xbox360`, `pc88`, `fmtowns`, `cdi`, `pcfx`, `3do`, `ti99`, `astrocade`, `loopy`, `channelf`, `odyssey2`); see [PHASE1_PORTS.md](documentation/PHASE1_PORTS.md)–[PHASE5_PORTS.md](documentation/PHASE5_PORTS.md). Levels 1–5 add 26 more experimental targets (`svision`, `arduboy`, `pockstat`, `vmu`, `megaduck`, `plus4`, `oric`, `x16`, `dragon`, `thomson`, `uzebox`, `pico`, `c128`, `msx2`, `samcoupe`, `x1`, `zxnext`, `mega65`, `cd32`, `archimedes`, `gp32`, `pc98`, `supracan`, `vsmile`, `gamecom`, `pippin`), bringing the total to **99 `--port` targets**; see [LEVEL1_PORTS.md](documentation/LEVEL1_PORTS.md), [LEVEL2_PORTS.md](documentation/LEVEL2_PORTS.md), [LEVEL4_PORTS.md](documentation/LEVEL4_PORTS.md) and [LEVEL5_PORTS.md](documentation/LEVEL5_PORTS.md). The Nano consoles are documented in [NANO_PORTS.md](documentation/NANO_PORTS.md), the per-target `#if` macros in [PLATFORM_CONDITIONALS.md](documentation/PLATFORM_CONDITIONALS.md) and the portable example matrix in [PORTABLE_EXAMPLES.md](documentation/PORTABLE_EXAMPLES.md). The **high-resource native group** used in the tables below is `msdos`, `portmaster`, `wasm`, `gamecube`, `wii`, `nds`, `3ds`, `switch`, `ps2`, `psp`, `xbox` and `android`; it links the same shared native runtime and exposes the desktop builtin set (with `dreamcast`, `saturn`, `n64` and `neogeo` also enabling `plat_console.c` desktop builtins: `start_scroll`, `stop_scroll`, `set_render_mode`, `get_render_mode`, `sprite_limit`, `culled_sprites`, `benchmark_metrics`, per-playback audio handles, `set_font`, and string saves).

## Language and feature support

| Feature | Where it is available |
| --- | --- |
| Entities, events, input, collision, HUD and text | Desktop and all native targets; the Nano subset is limited |
| Integer math (`sin`, `cos`, `atan2`, `min`, `max`, `clamp`, `floor`, `ceil`, `abs`, `lerp`) | Every native AOT target except Nano |
| Strings (`len`, `find`, `tonum`, `tostr`, `sub`/`slice`, `split`, `format`, `draw_string`) | Desktop, PS1, Dreamcast, Saturn, N64, Neo Geo, GBA, Genesis, SNES, Jaguar and the high-resource native group (`msdos`, `portmaster`, `wasm`, `gamecube`, `wii`, `nds`, `3ds`, `switch`, `ps2`, `psp`, `xbox`, `android`) |
| Arrays (`int a[N]`) | Desktop and every native AOT target except Nano; per-port budgets (64 cells on standard 8-bit/GBA, 512 MSX and Neo Geo, 1024 NES MMC3 PRG-RAM / WonderSwan / Genesis, up to 4096 on 32-bit targets) |
| `FUNCTION` / `call` | Desktop and every native AOT target; non-recursive with up to 8 nested calls in AOT (desktop allows recursion to depth 16). Nano supports `call` only on Vectrex |
| Scripted tilemaps (`map_*`) | Desktop, GBA, Genesis, PS1, Dreamcast, Saturn, N64 and the high-resource native group; GB, GBC, NES, SMS, GG, MSX, SG-1000, ColecoVision, C64, WonderSwan and NGPC use a sparse cell/event overlay |
| Static Tiled maps | All native targets except Nano |
| PCM / WAV audio | Desktop, PS1, Dreamcast, Saturn, N64, Neo Geo, SNES (WAV → BRR) and the high-resource native group |
| OGG/MP3 decoded on the host | Desktop, PS1, Dreamcast and the high-resource native group |
| Tone audio (`.m8t`) | Desktop, GBA, Genesis, SNES (converted to BRR), Jaguar and the 8-bit family |
| Fades | Desktop and native targets; Nano accepts them as no-ops |
| Persistent saves | Desktop `.sav`; GBA SRAM; Dreamcast VMU; Saturn BRAM; N64 EEPROM; Jaguar EEPROM (AOT path uses RAM); Neo Geo BRAM/card; MS-DOS `.SAV`; PortMaster files; WebAssembly `localStorage`; GameCube memory card; Wii/3DS SD files; Switch file next to NRO; PS2 memory card; PSP Memory Stick; Xbox `E:\UDATA`; Android app-private file; NDS saves are currently disabled (RAM only); most 8-bit ports are RAM-only (GB/GBC MBC5+RAM enables 32 KiB battery SRAM; NES MMC3 enables 8 KiB PRG-RAM) |

### Automatic cartridge expansion (large games)

When a game outgrows a console's unbanked cartridge window or internal RAM budget, the exporter automatically upgrades to banked mappers and expanded RAM:

- **Game Boy / Game Boy Color (`gb`, `gbc`):** >32 KiB switches automatically to **MBC5 + 32 KiB Cart-RAM + Battery** (`0x1B`, up to **8 MiB** ROM; Bank 0 runtime, Bank 1 assets, Banks 2..N events).
- **Master System / Game Gear (`sms`, `gg`):** >48 KiB switches automatically to **Sega Mapper** 16 KiB banks (up to **4 MiB** ROM).
- **NES (`nes`):** >32 KiB NROM-256 switches automatically to **MMC3** (`mapper 4`, up to **512 KiB** PRG); >64 array cells automatically places arrays in **8 KiB MMC3 PRG-RAM** (`$6000`–`$7FFF`, up to **1,024** cells).
- **PC Engine (`pce`):** HuCard banked assets supported up to **2.5 MiB** (SF2 mapper).
- **SNES (`snes`) & Genesis (`genesis`):** ROM size validation expanded up to **8 MiB**.
- **MSX (`msx`) & WonderSwan (`wswan`):** array budgets expanded to **512** cells (MSX) and **1,024** cells (WonderSwan).
| Desktop builtins (`start_scroll`, `stop_scroll`, `set_render_mode`, `get_render_mode`, `sprite_limit`, `culled_sprites`, `benchmark_metrics`, per-playback audio control, TTF/OTF fonts) | Desktop, the high-resource native group, and `dreamcast`, `saturn`, `n64`, `neogeo` (`plat_console.c`) |

## Building on Windows with MinGW-w64 and Raylib

```powershell
gcc -O2 -std=c99 src/compiler/main_compiler.c src/compiler/preprocessor.c src/compiler/compiler.c -o macoc.exe
gcc -O2 -std=c99 src/vm/main_runtime.c src/vm/vm.c src/hal/hal_raylib.c -I.toolchain/raylib/raylib-5.5_win64_mingw-w64/include -o macorun.exe -L.toolchain/raylib/raylib-5.5_win64_mingw-w64/lib -lraylib -lopengl32 -lgdi32 -lwinmm

.\macoc.exe game/main.maco game.pcode
.\macorun.exe game.pcode
```

The output argument is optional: `.\macoc.exe game/main.maco` saves `game/main.pcode` beside the source. Explicit output paths remain supported. Compiler errors now include the original source path and line, including errors inside nested `#include` files; see [BUILDING.md](BUILDING.md#source-diagnostics).

Alternatively, use the Windows Makefile:

```powershell
mingw32-make -f Makefile.windows
```

## Portability diagnostics and relocation

`tools/maco_doctor.py` is a cross-platform Python 3.9+ diagnostic and safe-configuration tool for moving Macondo to another directory or checking a host installation. It uses only the standard library and reads the active host section of `maco.config`.

On Windows, use the included batch launcher:

```bat
maco-doctor.bat
maco-doctor.bat --fix
```

On Linux/macOS:

```sh
python3 tools/maco_doctor.py
python3 tools/maco_doctor.py --fix
```

The doctor checks:

- `maco.config` syntax, `macoc`/`macorun` presence and host executable format (PE, ELF or Mach-O).
- Python 3.9+, configured tools and SDK directories (Java, FFmpeg, CMake, Ninja, Make, Bash, RetroArch, devkitPro, SGDK, PVSnesLib, PSn00bSDK and experimental console SDKs).
- Windows binaries or permissions on Linux/macOS hosts.
- IDE configuration in `IDE/config/settings.json`, `IDE/config/session.json` and cached RetroArch/RetroBat paths.

`--fix` preserves comments in `maco.config` and applies only safe changes: it rewrites absolute paths from a moved installation to relative paths, fills empty or broken tool/SDK entries when a candidate exists on `PATH` or under `.toolchain`, updates IDE engine/compiler/runtime paths, remaps session paths and refreshes cached emulator paths. It does not download SDKs, modify `.toolchain` contents or convert Windows binaries for another operating system.

When something is missing, the final report lists each missing tool or SDK with the official URL where it can be obtained; this list is omitted when there are no missing resources. Additional options include `--strict` (warnings also fail), `--host linux|macos|windows` (inspect a specific section), `--config PATH` and `--root PATH`. See [BUILDING.md](BUILDING.md#diagnose-and-relocate-the-installation) for the full host notes.

## Platform selection

The compiler accepts `--port` before or after the paths:

```bash
./macoc --port windows game/main.maco game.pcode
./macoc --port linux game/main.maco game.pcode
./macoc --port macos game/main.maco game.pcode
./macoc --port gba game/main.maco game-gba.gba
./macoc --port genesis game/main.maco game-genesis.bin
./macoc --port snes game/main.maco game-snes.sfc
./macoc --port ps1 game/main.maco game-ps1.cue
./macoc --port msdos game/main.maco game-msdos.exe
./macoc --port portmaster game/main.maco game-portmaster.zip
./macoc --port wasm game/main.maco game-wasm.html
./macoc --port gamecube game/main.maco game-gamecube.dol
./macoc --port wii game/main.maco game-wii.dol
./macoc --port nds game/main.maco game-nds.nds
./macoc --port 3ds game/main.maco game-3ds.3dsx
./macoc --port switch game/main.maco game-switch.nro
./macoc --port ps2 game/main.maco game-ps2.iso
./macoc --port psp game/main.maco game-psp.pbp
./macoc --port xbox game/main.maco game-xbox.xbe
./macoc --port android game/main.maco game-android.apk
./macoc --port dreamcast game/main.maco game-dreamcast.cdi
./macoc --port saturn game/main.maco game-saturn.cue
./macoc --port n64 game/main.maco game-n64.z64
./macoc --port jaguar game/main.maco game-jaguar.cof
./macoc --port neogeo game/main.maco game-neogeo.zip
./macoc --port ngpc game/main.maco game-ngpc.ngc
./macoc --port zx game/main.maco game-zx.tap
./macoc --port cpc game/main.maco game-cpc.dsk
./macoc --port apple2 game/main.maco game-apple2.dsk
./macoc --port bbc game/main.maco game-bbc.ssd
./macoc --port vic20 game/main.maco game-vic20.prg
./macoc --port atari7800 game/main.maco game-7800.a78
```

Only desktop targets (`windows`, `linux`, `macos`) generate `.pcode` (for `macorun`); without `--port`, the compiler produces P-code for the current host. Console and non-desktop exports always target their native format (no P-code in the exported image): `.gba` (GBA), `.bin` (Genesis), `.sfc` (SNES), `.cue`/`.bin` (PS1), `.cdi`/`.elf` (Dreamcast), `.cue`/`.iso` (Saturn), `.z64`/`.elf` (N64), `.cof` (Jaguar), `.zip` + XML (Neo Geo), `.ngc` (NGPC), etc. High-resource ports use the extensions `.exe` (MS-DOS), `.zip` (PortMaster), `.html` (WebAssembly), `.dol` (GameCube/Wii), `.nds`, `.3dsx`, `.nro`, `.iso` (PS2 CD/DVD), `.pbp` (PSP), `.xbe` plus `.iso` companion (Xbox) and `.apk` (Android). Aliases accepted by `--port` include `dos`, `web`/`emscripten`, `gc`/`ngc` (GameCube; use `ngpc` for Neo Geo Pocket Color), `ds`, `3dsx`, `nx`, `apk`, `ngp`, `intellivision`, `vcs`, `pc-fx`, `opera`, `ti-99`/`ti994a`, `bally`, `casio-loopy`, `channel-f`/`ves`, `videopac`/`o2`, `360`/`xenon`, `pc-88`, `fm-towns`/`towns`, `cd-i`, `pm`, `trs80`, `x68k`, `aga`, `n-gage`, `psvita`, `virtualboy`, `pd`, `gw-stm32`/`gameandwatch`, `ngcd`, `megacd`, `st`/`ste`, `32x`, `sv`/`supervision`/`watara`, `ab`, `pocketstation`/`pks`, `svmu`/`dcvmu`, `duck`/`cougarboy`, `c16`/`ted`, `atmos`/`oric1`, `cx16`/`commanderx16`, `dragon32`/`dragon64`/`d32`, `mo5`/`to7`, `uze`, `segapico`, `commodore128`, `sam`, `sharpx1`, `next`, `m65`, `amigacd32`, `arc`/`riscos`, `pc-98`/`pc9801`, `acan`/`superacan`, `v.smile`, `game.com` and `atmark`.

`--preprocess` writes the target-expanded source instead of P-code:

```powershell
.\macoc.exe --preprocess --port dreamcast game/main.maco build/main-dreamcast.maco
```

Only the active `#if` branch is emitted and `#include` files are resolved. The resource packagers consume the same output, so it is the reliable way to check which `ASSET` declarations survive for a port.

## Building on Linux / macOS

```bash
make run
make -f Makefile.macos run
make gba
make genesis
```

GBA requires devkitARM and libtonc; Genesis requires SGDK and Java. Configure paths in `maco.config`; see `BUILDING.md`. The corresponding HALs are `src/hal/hal_gba.c` and `src/hal/hal_genesis.c`.

To generate the platform example ROMs on Windows:

```powershell
.\macoc.exe --port gba examples/platform8bit/main.maco platform-example.gba
.\macoc.exe --port genesis examples/medium/platform/platform_game.maco platform-example.bin
```

GBA translates the supplied script's intermediate P-code to native events and converts its 16x16 sprites, Tiled maps and .m8t tones (no P-code/VM in the ROM). Genesis uses the same AOT translation and links it to its native SGDK runtime. See the native-console limits before selecting other examples. Intermediate files are placed under `build/exports/gba` or `build/exports/genesis`. GBA uses `gbafix` for the title and checksum; Genesis uses SGDK `sizebnd`.

## Resources in ROMs

Resource declarations belong to each game's `.maco` script. GBA and Genesis generate build-specific headers and manifests, validate the resource budget before compilation and check the ROM size before publication. An oversized ROM is not published.

Desktop executables contain P-code and declared resources (`sprite`, `sound`, `music`, fonts and map/tile files), compressed with DEFLATE. The runtime decompresses them on demand in memory without extracting files or requiring `assets/` beside the executable. Distribute `raylib.dll` with Windows games. GBA and Genesis require `.m8t` sound and music and synthesize those declared tones on the target hardware; PS1, Dreamcast, MS-DOS, PortMaster, WebAssembly and the devkitPro/next-console ports can decode OGG/MP3 on the host.

## Persistent variables, backgrounds and transitions

`save_var(name)` and `restore_var(name)` save and restore global `int`, `long`, `float`, `double` or `string` variables in a `.sav` next to the executable or P-code file (string persistence is supported on desktop and the high-resource native group). The examples save their records and a text variable. GameCube uses the memory card, Wii saves to `sd:/MCxxxxxxxx.SAV`, 3DS to `sdmc:/MCxxxxxxxx.SAV`, Switch next to the NRO, PS2 to the memory card, PSP to `ms0:/MACONDO.SAV`, Xbox to `E:\UDATA\MACONDO\MACONDO.SAV`, Android to app-private storage, and MS-DOS/PortMaster/WebAssembly use files, `saves/` or `localStorage`. Nintendo DS saves are currently disabled to avoid a libfat/calico render stall, so values remain in RAM. Phase/Wave PoC ports also keep values in RAM unless their port notes document a save device; the four native Phase runtimes (`vb`, `x68000`, `amiga`, `pcfx`) currently report storage capacity 0.

Scripts can show a background sprite with `draw_background(ID)` and configure transitions with `set_fade_color(r, g, b)`, `fade_in(frames)` and `fade_out(frames)`. The `ship` and `platform` examples include a **PRESS ENTER TO START** menu, pixel-art backgrounds, a **GAME OVER** screen and a faded return to the menu. Enemy ships respawn at random positions.

Available numeric types:

```text
int score=0;
long population=100000;
float speed=1.5;
double precision=3.14159;
string title="Macondo Platformer";
string score_label="COINS";
string instructions="ARROWS: MOVE  SPACE: JUMP";

ENTITY Enemy {
    int enemies=2;
    enemies += 1;
}

score += 100;
score = score + 100;

WORLD {
    draw_var(title, 8, 8);
    draw_var(score_label, 8, 28);
    draw_var(score, 78, 28);
    draw_var(instructions, 8, 224);
    draw_text("Literal text", 8, 48);
}
```

Variables declared outside an `ENTITY` block are global; variables inside one belong to that entity.

On GBA and Genesis, `float` and `double` use fixed two-decimal precision in P-code for low-spec hardware.

`draw_var(variable, x, y)` and `draw_text("text", x, y)` are declared in `WORLD` and remain visible each frame. Declare HUD text, including the title, as `string` variables or literals; the runtime does not add a fixed HUD title.

Builtins are declared in `src/compiler/builtins.maco`. `ASSET music` loops on desktop; GBA and Genesis generate their melody using hardware audio and omit the WAV to save space.

### Audio control

```maco
#define SFX_EXPLOSION 2
#define MUSIC_THEME 1
ASSET sound SFX_EXPLOSION "assets/explosion.wav";
ASSET music MUSIC_THEME "assets/theme.wav";
int sound_id = 0;
int music_id = 0;

WORLD {
    sound_id = play_sound(SFX_EXPLOSION);
    music_id = play_music(MUSIC_THEME);
    pause_sound(sound_id);
    pause_music(music_id);
    stop_sound(sound_id);
    stop_music(music_id);
    unload_resource(music, MUSIC_THEME);
}
```

`play_sound` and `play_music` can be called without assignment. When assigned to an `int` or `long`, they return a playback ID, or `-1` if the resource is not loaded, playback fails or the port does not support individual control. Playback initializers must be inside `WORLD` or an event. Invalid or unsupported controls do nothing. `stop_music()` stops all music, and `stop_sound_effects()` stops all effects. Unloading a resource stops playback where supported; reload it before playing again.

Desktop supports stopping and pausing sound and music. Each desktop resource has one active playback; replaying it replaces its previous ID. PS1 can stop individual sounds and music but cannot pause them. SNES can stop individual music, but cannot pause or control individual effects. Unsupported controls are ignored. IDs are temporary and must not be persisted between runs.

### Scene and resource cleanup

Entities use a fixed pool: destroyed slots can be reused by `spawn`, without dynamic allocation. An entity's children are not destroyed automatically:

- `destroy()` removes the current entity and ends its event.
- `destroy_entities(Enemy)` removes all active instances of that type and ends the calling event if it removes the caller.
- `destroy_all_entities()` removes every entity, including the caller, and ends its event.
- `clear_scene()` removes all entities **except the caller**, clears temporary draws, disables the map and background and stops effects where supported. Variables, music, fade and shared resources remain. Called from `WORLD`, it removes all entities.
- `set_tilemap(MAP_ID)` selects a declared `tiled` asset; `clear_tilemap()` disables its drawing and collision. `clear_background()` stops drawing the background. After `clear_scene()`, explicitly select the map and background required by the new scene.
- `stop_sound_effects()` and `stop_music()` stop playback without unloading assets. On SNES, effects cannot currently be stopped separately from music, so `stop_sound_effects()` does nothing.

Example transition from a controller that must survive:

```c
clear_scene();
set_tilemap(MAP_PLATFORM_1);
draw_background(SPR_BACKGROUND);
spawn(Player, 32, 200);
```

`clear_scene()` does not unload shared resources or erase global variables. Loading and unloading are controlled separately:

```c
// ASSET sprite SPR_COIN_IDLE "assets/sprites/platform_coin.bmp";
load_resource(sprite, SPR_COIN_IDLE);
if (resource_loaded(sprite, SPR_COIN_IDLE)) {
    spawn(Fruit, 112, 200);
}
// When leaving the game:
unload_resource(sprite, SPR_COIN_IDLE);
```

Supported types are `sprite`, `sound`, `music`, `font`, `tile` and `tiled`; the ID must match a declared `ASSET`. A `load_resource(type, ID)` anywhere in an event makes that asset **explicitly managed**: it is not loaded at startup, even when the instruction is conditional. Other assets remain automatically loaded. Using only `unload_resource` does not change initial loading. Operations are idempotent; if memory is unavailable or loading fails, `resource_loaded` returns false and loading can be retried. Unloaded resources cannot be drawn or played. If the active background or font is unloaded, select it again using `draw_background` or `set_font` after loading it.

On PS1, converted data resides on CD; loading allocates VRAM or SPU memory and unloading makes that space reusable. Maps occupy RAM only while loaded, and shared tiles remain until no map uses them. CD reads are synchronous and may pause the game. Separately declared `tile` assets are metadata: PS1 graphics memory is managed by the `tiled` maps that use them. Desktop releases textures and decoded audio; packaged resources remain compressed in the executable until requested. SNES ROM resources and VRAM/SPC positions are static: logical resource state is native, and unloading does not recover physical memory. GBA's AOT export implements logical load/unload and scene cleanup through the shared native runtime; Genesis's native export implements native scene/resource semantics.

Declare Tiled resources alongside sprites and sounds:

```text
ASSET tile TILE_PLATFORM "examples/medium/platform/platform_tiles.png";
ASSET tiled MAP_PLATFORM_1 "examples/medium/platform/platform_tiled_1.json";
```

For `ASSET tiled`, the packager includes the JSON/TMJ/TMX, external TSJ tilesets and their PNG images.

## Extended language examples

- `examples/medium/nebula_vanguard`, `lumen_land`, `echoes_of_alder`,
  `sugar_cascade`, `nocturne_keep` and `iron_meridian` are six complete
  original console games (Galaga-, Mario Land 2-, Zelda-, match-three,
  Castlevania- and Contra-style respectively) with two levels, tilemaps,
  parallax adaptation, music/sound, per-target resource conditionals and
  documented gameplay; `brickbound` (Mario-style fixed-point platformer),
  `cobalt_jackal` (Contra-style vertical slice), `frost_summit`,
  `steel_citadel` and `chess_lite` complete the playable catalogue. See
  [examples/medium/README.md](examples/medium/README.md).
  `examples/beginner/platform8bitcolor` is the colour penguin platformer used
  by the native portable/console example builds.
- `examples/test/rpg_text_effects` is a text RPG that demonstrates the
  typewriter effect (`sub`), `len`/`find`/`split`/`tonum`/`tostr`/`format`,
  `draw_string` and all integer math helpers, with literal fallbacks for
  8/16-bit targets.
- `examples/hard/procedural_cavern` demonstrates `map_generate`, `map_get`,
  `map_set`, `map_set_solid`, per-cell events and pixel queries, using baked
  Tiled maps on consoles.

These examples include local asset generators, color/Game Boy artwork and platform
conditionals. Console AOT code includes sine/atan2 LUTs only when the script
uses trigonometry.

## Low-spec benchmark

`examples/test/benchmark/main.maco` combines animated sprites, a simulated tile strip, a Tiled map, text and audio. It displays measured FPS, active entities and sprite calls, with staged loads from 29 to 61 entities. See `examples/test/benchmark/README.md` for controls, builds, and metric and port limitations. On NES the exporter automatically selects NROM or MMC3 data/code-banking profiles when a project overflows the smaller layout (see [NES_MMC3.md](documentation/NES_MMC3.md)).

`benchmark_metrics(fps, entities, sprites)` writes three distinct `int` or `long` variables. Call it once per frame: FPS is calculated over windows of at least one second, `entities` includes invisible entities, and `sprites` counts submissions to the HAL in the previous frame rather than visible objects. The clock uses milliseconds on desktop and native VBlank/SDK clocks on supported consoles; unsupported ports return `-1`. Measurements include their own cost.

## Platform example with Tiled

A Tiled-compatible example map is included in:

- `examples/medium/platform/platform_tiled_1.json`
- `examples/medium/platform/platform_tiles.tsj`
- `examples/medium/platform/platform_game.maco`

The example includes a **PRESS ENTER TO START** screen, pixel-art background, player, enemies, fruit, and a faded return to the menu after **GAME OVER**. To generate the GBA ROM:

```bash
make platform-gba
```

To create only the resource package:

```bash
make platform-resources
```

The example separates entities using `#include` under `examples/medium/platform/entities/`. The player and enemies alternate walking frames and use `flip` when changing direction; coins use four frames to simulate spinning. Additional BMPs and backgrounds can be generated with `tools/make_platform_animations.py` and `tools/make_example_backgrounds.py`. On Windows use `mingw32-make -f Makefile.windows platform-example`. Console exports expect these assets to exist and do not overwrite them automatically.

`examples/medium/platform/config/constants.maco` centralizes font, sprite, map, music and sound IDs and HUD coordinates. `tools/generate_platform_music.py` creates an 8 kHz mono PCM theme also used by the ship example. Configured size limits are 32 MiB for GBA and 4 MiB for Genesis.

## SNES and PlayStation ports

SNES and PS1 build native `.sfc` ROM or `.cue`/`.bin` images with no embedded P-code or VM. SNES uses a static pre-rendered Tiled level, BG text and BRR audio; PS1 uses BMP sprites, supported Tiled maps, CD streaming and audio through the SPU. Font conversion requires Java 11 or later. Map limitations remain and physical hardware has not been certified; see `src/ports/snes/PORTING.md` and `src/ports/ps1/PORTING.md` for current scope.

```powershell
.\macoc.exe --port snes examples/medium/platform/platform_game.maco platform-example.sfc
.\macoc.exe --port ps1 examples/medium/platform/platform_game.maco platform-example-ps1.cue
```

## High-resource native ports (experimental)

MS-DOS, PortMaster, WebAssembly, GameCube, Wii, NDS, 3DS, Switch, PS2, PSP,
Xbox and Android share the native RGB565 AOT runtime and expose the desktop
builtin set (arrays, functions, writable strings, scripted maps, TTF/OTF fonts
rasterized on the host, per-playback audio, scrolling, render info and
benchmark metrics) with 64 entity slots and 4096 array cells. Install the
toolchains with `python tools/setup_msdos_windows.py`,
`python tools/setup_portmaster_windows.py`, `python tools/setup_wasm_windows.py`,
`python tools/setup_devkit_ports.py --install` and
`python tools/setup_next_ports.py`. OGG/MP3 sources are decoded on the host
with FFmpeg and embedded as PCM. See
[DEVKIT_PORTS.md](src/ports/DEVKIT_PORTS.md) for GameCube, Wii, NDS, 3DS and
Switch (note: NDS saves are currently disabled, values stay in RAM) and
[NEXT_PORTS.md](documentation/NEXT_PORTS.md) for PS2, PSP, Xbox and Android
(PS2 exports a CD/DVD `.iso` with external `ASSETS/` and embeds only its `audsrv.irx` audio driver in `BOOT.ELF`; Saturn stores `GRAPHICS.BIN`/`AUDIO.BIN` in `ASSETS/` and videos as separate files on its ISO outside `A.BIN`; Xbox also writes a
companion `.iso` for xemu; Android builds an arm64-v8a APK).

## New experimental console ports

Dreamcast, Saturn, N64, Atari Jaguar and Neo Geo AES/MVS can cross-build the
VM/platform example into ELF, CUE/ISO, Z64, RAM-loaded COFF and ZIP cartridge
chips respectively. The shared ROM pipeline supports BMP/PNG sprites, TTF/OTF
fonts, a finite orthogonal Tiled subset, scrolling and fades. N64, Dreamcast,
Saturn and Jaguar have native PCM mixers; Neo Geo has a native ADPCM-A Z80/ROM
audio driver. Jaguar and Neo Geo now include native save-device implementations.
The Wave-1 native ports (MSX, Atari 8-bit/5200, Lynx, C64, WonderSwan) are
documented in [WAVE1_PORTS.md](documentation/WAVE1_PORTS.md).

PS2, PSP, Xbox and Android use the same native RGB565 runtime with gsKit,
PSP GU, nxdk/SDL2 and EGL/GLES2 backends. Install their SDKs with
`python tools/setup_next_ports.py`; see
[NEXT_PORTS.md](documentation/NEXT_PORTS.md).

Jaguar now passes full framebuffer, clipped/faded blitter, text and audio probes
in Virtual Jaguar. N64 passes video/audio and EEPROM round-trip smoke tests in
ParaLLEl N64. The Z80 Neo Geo sound ROM passes its executable-register probe.
Dreamcast produces a validated MIL-CD `.cdi`; physical hardware and a few
full-system emulator details are still external validation tasks. **These ports
remain experimental and are not physical-hardware-certified.**

### Wave-2 software-rendered ports

ZX Spectrum, Amstrad CPC, Apple II, BBC Micro, Commodore VIC-20 and Atari 7800
export native code with a software bitmap/tile renderer. ZX and CPC use z88dk
(TAP and DSK appmakers), Apple II uses cc65 + AppleCommander (ProDOS DSK), BBC
uses cc65's freestanding `none` target and a DFS SSD packer, VIC-20 uses cc65
with an 8 KiB+ RAM profile, and Atari 7800 uses a 160×64 Maria 160A window that
fits the console's 4 KiB RAM. See [WAVE2_PORTS.md](documentation/WAVE2_PORTS.md)
for dependencies, limits and validation commands. `python tools/setup_wave2_windows.py`
downloads z88dk and AppleCommander into `.toolchain` when they are missing.

### Neo Geo Pocket Color

Neo Geo Pocket Color (`--port ngpc`, alias `--port ngp`) exports a 128 KiB
`.ngc` cartridge using the open-source NgpCraft TLCS-900/H compiler, assembler
and linker. The runtime uses K2GE 2bpp tiles with per-cell palettes, 16x16
hardware sprites, a streamed 32-column map ring and T6W28 tones through a small
Z80 driver. Run `python tools/setup_ngpc_windows.py` once to install the
toolchain into `.toolchain/ngpc`. See [NGPC_PORT.md](documentation/NGPC_PORT.md)
for the graphics/audio pipeline, limits and validation commands.

SDKs and native tools remain in `.toolchain` (`console-ports`, `devkitPro`,
`ps2dev`, `pspdev`, `android-ndk-r30`, `android-sdk` and `next`). Emulators are
not bundled: the IDE launches the configured RetroArch (`retroarch` in
`maco.config`) and falls back to [RetroBat](https://www.retrobat.ovh/) when a
port such as Switch only has a standalone RetroBat emulator. Configure both in
**Macondo > Settings**; the IDE caches their compatibility lists in
`IDE/config/retroarch_cores.json` and `IDE/config/retrobat_systems.json`. See
[console port status, reproducible setup, commands and
limitations](src/ports/CONSOLE_PORTS.md) and the
[devkitPro port notes](src/ports/DEVKIT_PORTS.md).

## License

Macondo Game Engine is licensed under GNU GPL version 2. Copyright (C) 2021 Colombian Developers. It is not affiliated with other game development tools.
