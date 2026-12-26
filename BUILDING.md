# Build configuration and port exports

`macoc` reads `maco.config` next to its executable. Keep `tools/`, `src/`, the example assets, and the configuration alongside the compiler; the directory containing the configuration is the Macondo installation root. `macorun` is the desktop runtime, not a build tool, and does not read this configuration.

## Configure the host

The file uses INI sections `[common]`, `[windows]`, `[linux]`, and `[macos]`. A nonempty host-specific value overrides `[common]`. Paths containing a slash are relative to the configuration file unless absolute. Bare executable names are searched on `PATH`; directory and runtime values are always paths relative to the configuration file unless absolute. Do not quote values. Input and output arguments, unlike configuration paths, are relative to the shell's working directory. Examples:

```ini
[windows]
python = C:/Program Files/PyManager/python.exe
psn00bsdk = .toolchain/psn00bsdk/PSn00bSDK-0.24-win32
ffmpeg = .toolchain/common/ffmpeg/windows-x64/ffmpeg.exe
runtime_windows = macorun.exe
runtime_linux = .toolchain/runtimes/linux/macorun

[linux]
python = python3
devkitarm = /opt/devkitpro/devkitARM
libtonc = /opt/devkitpro/libtonc
gbafix = /opt/devkitpro/tools/bin/gbafix
```

The checked-in Windows settings reflect the tools found on the current machine. Python is installed outside `.toolchain`; devkitARM, libtonc, gbafix, MSYS2 and the Wonderful Toolchain are under `.toolchain/devkitPro` (Wonderful is at `.toolchain/devkitPro/msys2/opt/wonderful`). Update the paths when moving the project, or install tools elsewhere and point the configuration there. Normal exports do not download or install SDKs. The optional `tools/bootstrap_console_sdks.py` downloads source snapshots for the new experimental ports into `.toolchain`; `tools/setup_n64_sdk.py` builds the downloaded N64 SDK locally; `tools/setup_wave2_windows.py` downloads z88dk 2.5 and AppleCommander 1.9.0 for the ZX/CPC/Apple II ports; `tools/setup_ngpc_windows.py` installs the open-source NgpCraft TLCS-900/H toolchain for Neo Geo Pocket Color; `tools/setup_next_ports.py` downloads PS2DEV, PSPDEV, nxdk/LLVM and the Android NDK/SDK. See [the new console port status](src/ports/CONSOLE_PORTS.md) and [PS2/PSP/Xbox/Android](documentation/NEXT_PORTS.md). To bootstrap Python, `macoc` selects a nonempty host `python`, then `[common]` `python`, then `MACO_PYTHON`, then `python3` on `PATH`. An explicitly configured but missing Python is an error. Python 3.9 or later is required for exports; compiling P-code alone does not require Python or a console SDK. If the file is absent, the build driver warns and uses defaults.

Use a toolchain built for the **host operating system and CPU**. The Windows SDK binaries currently under `.toolchain` cannot run natively on Linux or macOS. Install native equivalents and configure the corresponding section. Executable formats and architectures must be compatible with the host.

| Target | Build dependencies |
| --- | --- |
| Desktop | Python 3.9+, a prebuilt `macorun` for the target; Raylib shared libraries may be required at runtime. Building `macoc`/`macorun` themselves also requires a C compiler and Raylib. |
| GBA | devkitARM (`arm-none-eabi-gcc`, `arm-none-eabi-objcopy`, `gba.specs`), libtonc headers and library, and `gbafix`. Configure `devkitarm`, `libtonc`, `gbafix`. |
| Genesis | SGDK, its M68K tools and resource/size JARs, and Java 11+ JDK. On Linux/macOS, also install GNU Make, a compatible `m68k-elf-` compiler/binutils, and native `convsym`, `sjasm`, `mac68k`, and `bintos`. Configure `sgdk`, `java`, `make`, and optionally `m68k_prefix`, `m68k_gcc`, `m68k_ar`, `m68k_ld`, `m68k_nm`, `m68k_objcopy`, `convsym`, `sjasm`, `mac68k`, `bintos`. |
| SNES | PVSnesLib including 816-tcc, WLA-DX (wla-65816, wla-spc700, wlalink), gfx4snes, snesbrr, 816-opt and constify; GNU Make. Windows additionally requires MSYS2 Bash, make, cygpath and shell utilities. Configure `pvsneslib`, `bash` (Windows) and `make` (Unix). |
| MSX | GBDK-2020/SDCC Z80 tools (`gbdk`) and the project's own MSX CRT. |
| Atari 8-bit, Atari 5200, Atari Lynx | cc65 with `atari.lib`, `atari5200.lib` and `lynx.lib`. |
| Commodore 64 | cc65 with `c64.lib`. |
| WonderSwan Color | Wonderful Toolchain (`wonderful`, normally `devkitPro/msys2/opt/wonderful`) and its MSYS2 `bash`. |
| ZX Spectrum, Amstrad CPC | z88dk 2.5 (`z88dk`), including `zcc`, the SDCC frontend and the TAP/DSK appmakers. |
| Apple II | cc65 with `apple2.lib`, plus AppleCommander 1.9.0 (`applecommander`) and Java 11+ (`java`) for the ProDOS image. |
| BBC Micro | cc65 with `none.lib`; no `bbc.lib` is required. The exporter links a custom Mode 5 startup and the `tools/bbc_ssd.py` DFS packer. |
| Commodore VIC-20 | cc65 with `vic20.lib`; the PRG expects an 8 KiB or larger RAM expansion. |
| Atari 7800 | cc65 with `atari7800.lib` and the 32 KiB cartridge linker script. |
| Neo Geo Pocket Color | NgpCraft TLCS-900/H toolchain (`ngpcraft`). `tools/setup_ngpc_windows.py` installs the pinned Windows release under `.toolchain/ngpc`; no proprietary Toshiba compiler is required. |
| Game Boy Color, Master System, Game Gear | GBDK-2020 (`gbdk`), the same installation used by the native GB port. |
| PC Engine | cc65 with `lib/pce.lib` (`cc65`), the same installation used by the native NES port. |
| PS1 | PSn00bSDK with MIPS compiler, elf2x and mkpsxiso; CMake 3.21+ and Ninja. Java 11+ JDK is additionally required when the game declares a TTF/OTF font. Configure `psn00bsdk`, `cmake`, `ninja`, and `java`. |
| Dreamcast (experimental) | KallistiOS + SH4/ARM tools, scramble, xorrisofs and cdi4dc. Configure `kallistios` and `dreamcast_env`. Export `.cdi` for a self-boot disc with external graphics/audio; `.elf` is diagnostic only. See [PORTABLE_EXAMPLES.md](documentation/PORTABLE_EXAMPLES.md). |
| Saturn (experimental) | Installed libyaul + SH2 tools and xorrisofs. Local Windows package is fetched by `tools/fetch_native_console_sdks.py`; configure `libyaul`. Default export is native AOT using `platform8bit` and PCM WAV; the ISO keeps `GRAPHICS.BIN`/`AUDIO.BIN` in `ASSETS/` and videos outside `A.BIN`; CUE/ISO and Yaba Sanshiro startup verified. Explicit `.project` retains the VM SDK project. |
| N64 (experimental) | MIPS64 GCC/newlib, libdragon/libdragonsys and n64tool. Configure `n64_inst` and `n64_compat_ipl3`; tools already exist locally. Default export is native AOT with pre-rendered maps and PCM WAV. Z64/ELF cross-build and ParaLLEl video/PCM verified. For this libdragon-based port, use ParaLLEl; Project64 and other emulators are not guaranteed. |
| Jaguar (experimental) | Generic m68k-elf GCC/binutils/libgcc (Windows reuses SGDK's tools in `.toolchain`), freestanding GNU startup and local COFF packager. Native AOT events, pre-rendered maps, blitter sprites and .m8t tones; BigPEmu smoke-tested with `platform8bit`. Scores currently stay in RAM. |
| SG-1000, ColecoVision (experimental) | SDCC Z80 compiler, ASxxxx assembler, makebin and `z80.lib` from the existing GBDK installation in `.toolchain`. Original freestanding startup; no additional SDK needed. ColecoVision requires a BIOS supplied by the user to test in Mesen. |
| Neo Geo AES/MVS (experimental) | Original GPL-2.0 freestanding m68k CRT, M1 Z80 ADPCM-A driver, generic m68k tools and local chip/software-list packager. Default AOT export uses `platform8bit`, hardware map strips and PCM WAV converted to ADPCM-A; scores stay in RAM. MAME requires the ZIP and companion XML. Explicit `.project` retains the VM/BRAM/card SDK project. |
| PS2, PSP, Xbox, Android (experimental) | ps2dev/gsKit, pspdev, nxdk + LLVM + SDL2, and the Android NDK/SDK. Run `python tools/setup_next_ports.py` to download the pinned SDKs into `.toolchain`; it also builds nxdk's `extract-xiso` under `.toolchain/next/xbox/tools` for xemu xISO images. All four share the native RGB565 AOT runtime; see [NEXT_PORTS.md](documentation/NEXT_PORTS.md). |

SGDK and PVSnesLib Makefiles do not reliably support spaces in the SDK or project installation directory; the driver rejects such paths. Other paths, including Python, source files and outputs, may contain spaces. SNES builds clean generated files in `src/ports/snes_native`; the other intermediate files are placed in `build/exports/<port>`. Genesis uses a generated project under `build/exports/genesis`, not inside the SDK. Build directories are shared per port; do not run exports for the same port concurrently.

## Diagnose and relocate the installation

`tools/maco_doctor.py` is a cross-platform Python 3.9+ diagnostic tool for moving the project to another directory or checking a host configuration. It uses only the standard library and reads the active host section of `maco.config`:

```sh
# Linux / macOS: diagnostics only
python3 tools/maco_doctor.py

# Apply safe path/config fixes
python3 tools/maco_doctor.py --fix
```

On Windows use the included batch launcher (it tries `py -3`, then `python`, then `python3`):

```bat
maco-doctor.bat
maco-doctor.bat --fix
```

The diagnostic checks the installed `macoc`/`macorun` binaries and their host executable format, `maco.config` syntax, configured tools and SDK directories, Python 3.9+, host/toolchain mismatches, and the IDE configuration (`IDE/config/settings.json`, `session.json` and cached emulator paths). When something is missing, the final summary lists the corresponding download/setup URL for each missing tool or SDK. Use `--strict` to return a non-zero exit code for warnings as well as errors, or `--host linux|macos|windows` to inspect a specific configuration section.

`--fix` preserves comments in `maco.config` and only applies safe changes: it rewrites absolute paths inside a moved installation to relative paths, fills missing/empty tools or SDK entries when a candidate already exists on `PATH` or under `.toolchain`, updates the IDE engine/compiler/runtime paths, remaps session paths from the previous engine root, and refreshes cached RetroArch/RetroBat paths when possible. It does **not** download SDKs, modify `.toolchain` contents, or convert Windows binaries for another operating system. On Linux/macOS install native toolchains and rebuild `macoc`/`macorun` first; `.toolchain/` is git-ignored and is not included in a fresh clone.

## Build and export

Rebuild `macoc` after changing its source, for example:

```sh
# Linux
make
# macOS
make -f Makefile.macos
# Windows (MinGW, from PowerShell or cmd)
.toolchain/mingw/mingw64/bin/mingw32-make.exe -f Makefile.windows
```

The Makefiles used to build the compiler itself have their own compiler/Raylib settings; they do not read `maco.config`. In particular `Makefile.windows` uses `python3` on `PATH` when copying Raylib; override `PYTHON` if needed. Linux/macOS require a native C compiler and Raylib development libraries.

```sh
# P-code only, for any target; no SDK required
./macoc --port gba examples/platform/platform_game.maco game-gba.pcode
# Desktop native executable (on Windows use macoc.exe and game.exe)
./macoc --port linux examples/platform/platform_game.maco game
# Console ROM or disc image
./macoc --port gba examples/platform8bit/main.maco game.gba
./macoc --port genesis examples/platform/platform_game.maco game.bin
./macoc --port snes examples/platform/platform_game.maco game.sfc
./macoc --port ps1 examples/platform/platform_game.maco game.cue
./macoc --port ps2 examples/beginner/platform8bitcolor/main.maco game.elf
./macoc --port psp examples/beginner/platform8bitcolor/main.maco game.pbp
./macoc --port xbox examples/beginner/platform8bitcolor/main.maco game.xbe
./macoc --port android examples/beginner/platform8bitcolor/main.maco game.apk
```

The output argument is optional. `macoc path/to/game.maco` writes `path/to/game.pcode`, next to the source rather than in the current working directory. `macoc --port gba path/to/game.maco` also writes P-code there without requiring the GBA SDK. An explicit output argument keeps its existing behavior.

For loose desktop P-code, relative asset paths are searched first beside the P-code file, then relative to the runtime's working directory. The IDE writes P-code beside its source and starts the runtime from the engine directory, so both game-local resources and existing `examples/...` paths work. When writing P-code to a different directory, keep its resources alongside it or use paths relative to the working directory. Embedded desktop exports continue to use their packaged resources first.

Without `--port`, `macoc` produces P-code for the current host. With an explicit port, a `.pcode` output always produces P-code only. Otherwise desktop targets embed the P-code and declared assets in the configured `runtime_<target>`; SNES requires `.sfc` and PS1 requires `.cue`, producing a matching `.bin`. Cross-desktop export does **not** cross-compile the runtime: supply a separately built target runtime in the active host section. The driver checks its executable format, not its CPU architecture or dependent shared libraries. Windows games using dynamic Raylib need `raylib.dll` distributed with the game.

GBA, GB/NES and Genesis compile the supplied script ahead of time to native C, with no embedded P-code or VM. Use the platform-conditional examples under `examples/beginner` and `examples/test` (16x16 sprites, up to two Tiled maps and .m8t audio); unsupported scripts/assets are rejected. Genesis now exports the selected script, not a fixed platform-example program. SNES compiles the script to native code and rejects unsupported scripts and PS1 is an experimental native AOT port. Game Boy Color (`.gbc`), Master System (`.sms`), Game Gear (`.gg`) and PC Engine (`.pce`) are native ports; see `documentation/NATIVE_CONSOLES.md`. Genesis converts the selected source's active assets; the legacy fixed program is no longer the default export. Missing example-generated images should be created explicitly using `tools/make_platform_animations.py` and `tools/make_example_backgrounds.py`; exports no longer overwrite those files automatically. See `src/ports/snes/PORTING.md` and `src/ports/ps1/PORTING.md` for feature limits.

For an already compiled P-code file, the cross-platform driver can also be run directly:

```sh
python3 tools/build_port.py gba path/to/game.maco path/to/game.pcode game.gba
bash tools/build_ps1.sh path/to/game.maco path/to/game.pcode game.cue
```

Windows wrappers such as `tools/build_ps1.ps1` take `-SourceMaco`, `-Pcode`, and `-Output`. The `.sh` and `.ps1` wrappers select Python from the configuration; when directly calling `build_port.py`, `Makefile.gba` or `tools/Makefile.genesis`, choose Python yourself. For the separate experimental Genesis VM benchmark, build `macoc` first, then run `bash tools/build_genesis_benchmark.sh` or `powershell -File tools/build_genesis_benchmark.ps1`. The benchmark requires its existing example assets and uses the same SGDK configuration.

## Conditional platform assets

`macoc` now defines target macros such as `MACONDO_WIN`, `MACONDO_PS1`,
`MACONDO_DREAMCAST`, `MACONDO_LOW_RESOURCE`, `current_platform` and `gba_os`.
Use `#if` / `#elif` / `#else` / `#endif` to select ASSET declarations; packagers
consume the exact same target-preprocessed source. The examples select `.m8t`
for tone ports and PCM `.wav` for desktop/PS1/Dreamcast/N64/Saturn/Neo Geo.
Rebuild `macoc` before using these scripts or their packagers. The 0/1 macros
`MACONDO_SOUND_WAV`, `MACONDO_SOUND_OGG`, `MACONDO_SOUND_MP3` and
`MACONDO_SOUND_M8T` describe accepted source formats. PS1/Dreamcast exports can
convert OGG/MP3 using FFmpeg on the host. The Windows configuration points to
`.toolchain/common/ffmpeg/windows-x64/ffmpeg.exe`; other hosts can set `ffmpeg`
in their `maco.config` section or use PATH. `MACONDO_FFMPEG`, if nonempty,
overrides the configuration. Paths in the configuration are relative to that
file. FFmpeg is resolved only when conversion is required. The bundled Windows
binary is GPLv3; see its license and notice before redistribution. Conversion
to mono and the target encoding can change quality; Dreamcast stores PCM, not
compressed samples. See [PLATFORM_CONDITIONALS.md](documentation/PLATFORM_CONDITIONALS.md)
and `examples/test/audio_formats/README.md`. The organization and dependencies
of `.toolchain` are documented in [.toolchain/README.md](.toolchain/README.md).

Desktop supports opt-in versioned native libraries, loaded once at startup;
rebuild both compiler and runtime. They are separate files and must be deployed
next to the P-code or executable, not embedded resources. Console targets reject
active imports. See `documentation/macondo.html#native-plugins` and the Windows
example in `examples/hard/chipmunk_game`.

## Source diagnostics

Compiler and preprocessor errors report the original absolute source path and 1-based line number, including files expanded through nested `#include` directives:

```text
D:\games\project\entities\controller.maco:4: error: Unexpected text after '{': invalid tokens
```

The preprocessor preserves source locations with internal `#line` records. Blank lines, comments, macro definitions and returning from an included file do not shift reported lines. Missing includes report the requested file and an `included from here` note at the calling directive. No new P-code is written when preprocessing or compilation fails; a previous successful output is left untouched, and the IDE does not run it after a failed compile.

The compiler is line-oriented: use one statement per line, terminated by `;`, and place block bodies on following lines. Empty `WORLD {}` blocks and the existing single-line `if (key_down(...)) x +=/-= integer;` movement form remain supported. Legacy unbraced `ON_CREATE`/`ON_UPDATE` events remain supported. Text after block headers, unknown statements, malformed calls/arguments, missing delimiters and unmatched braces are rejected rather than ignored. Overlong source lines (more than 511 characters) and recursive/overlong macro expansion also produce explicit errors.

## Tests

```sh
python3 -m unittest discover -s tools -p 'test_build_port.py'
python3 -m unittest tools.test_maco_doctor -v
python3 -m unittest discover -s tools -p 'test_console*.py'
python3 -m unittest discover -s tools -p 'test_native_platforms.py'
python3 -m unittest discover -s tools -p 'test_native_console_aot.py'
python3 -m unittest discover -s tools -p 'test_platform_conditionals.py'
python3 -m unittest discover -s tools -p 'test_audio_formats.py'
python3 -m unittest discover -s tools -p 'test_audio_conversion.py'
python3 -m unittest discover -s tools -p 'test_compiler_diagnostics.py'
python3 -m unittest discover -s tools -p 'test_ps1*.py'
python3 -m unittest tools.test_next_ports -v
python3 tools/validate_next_ports.py
```

Set `MACO_TEST_COMPILER` to the absolute path of a freshly built `macoc` to enable the compiler/configuration integration cases in `test_build_port.py`. Console integration tests require actual SDKs and are host-specific; successful cross-platform source handling does not prove that the configured SDK supports that host.
