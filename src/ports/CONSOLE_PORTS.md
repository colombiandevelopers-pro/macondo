# Native console ports (Dreamcast, Saturn, N64, Jaguar, Neo Geo, NGPC and devkitPro targets)

> The six Wave-1 8-bit ports (MSX, Atari 8-bit, Atari 5200, Atari Lynx,
> Commodore 64 and WonderSwan) are documented in
> [WAVE1_PORTS.md](../../documentation/WAVE1_PORTS.md). They share the same
> native AOT pipeline and asset optimizations.
>
> The six Wave-2 software-rendered ports (ZX Spectrum, Amstrad CPC, Apple II,
> BBC Micro, Commodore VIC-20 and Atari 7800) are documented in
> [WAVE2_PORTS.md](../../documentation/WAVE2_PORTS.md).
>
> The native GameCube, Wii, Nintendo DS, Nintendo 3DS and Nintendo Switch ports
> are documented in [DEVKIT_PORTS.md](DEVKIT_PORTS.md).
>
> The native PlayStation 2, PSP, Xbox and Android ports are documented in
> [NEXT_PORTS.md](../../documentation/NEXT_PORTS.md).

Dreamcast exports native AOT code. Normal Saturn, N64 and Neo Geo exports
now compile `platform8bit` events to native AOT code with pre-rendered/hardware
maps and PCM WAV, without an interpreter. Neo Geo Pocket Color uses the
open-source NgpCraft TLCS-900/H toolchain and native AOT code with K2GE
tile/sprite graphics and T6W28 tones; see
[NGPC_PORT.md](../../documentation/NGPC_PORT.md). See the native-console guide below;
the VM capabilities and save devices documented here remain available in an
explicit `.project` SDK/probe export. Jaguar's
normal `.cof` export now uses **native AOT events** with `platform8bit`; see
[the native-console guide](../../documentation/NATIVE_CONSOLES.md). The Jaguar
VM/backend capabilities described below are retained for explicit `.project`
exports and hardware probes, not the default AOT game (which currently keeps
scores in RAM). Graphics,
audio, typed persistent variables and native packaging are implemented within
the limits below. **Successful builds/emulator checks are not physical-hardware
certification.** Targets remain labelled experimental in the IDE.

## Native outputs and backends

| Console | Output | Graphics | Audio | Save device |
| --- | --- | --- | --- | --- |
| Dreamcast | ELF or self-boot MIL-CD `.cdi` | RGB565 software framebuffer | Eight-voice PCM through AICA; WAV or host-decoded OGG/MP3 sources | Per-game VMU package/file, 2048-byte payload |
| Saturn | `.cue` + `.iso` | Double-buffered VDP2 RGB bitmap | PCM mix through an SCSP ring | Per-game internal BIOS backup-RAM file, 2048 bytes |
| N64 | `.z64` or ELF | RGBA5551 framebuffer | Eight-voice PCM through AI callbacks | Cartridge 4-kilobit EEPROM, 512 bytes |
| Atari Jaguar | RAM-loaded `.cof` | Double-buffered 320x240 object list; hardware blitter clears/copies/font rectangles, clipped flip fallback | Stereo PCM FIFO at about 7.99 kHz through JERRY PIT/SSI | Cartridge Microwire EEPROM, 128 bytes, if fitted |
| Neo Geo AES/MVS | P/S/M/V/C `.zip` + software-list `.xml` | Native C-ROM sprites, per-image palettes, fixed-layer diagnostic text | Five ADPCM-A effects plus looping music on channel six, original Z80 driver | BIOS-owned per-game MVS BRAM block, or AES/MVS memory card; 512-byte payload |
| Neo Geo Pocket Color | `.ngc` | K2GE 2bpp tilemap with per-cell palettes and 16x16 hardware sprites | T6W28 PSG through a small Z80 polling driver, `.m8t` tones | RAM-only scores (flash save is a later extension) |

Jaguar lists/buffers are explicitly aligned: the previous eight-byte descriptor
alignment caused linker-layout-dependent incomplete images. Text, full raster,
unaligned blits, clipped flips and hardware fade expansion have dedicated probes.
Jaguar fades use a fast 64-level ordered dissolve, not a slow per-pixel RGB blend.
Generated Jaguar textures have a native transparent-zero blitter representation.

Neo Geo now uses an **original GPL-2.0 runtime and sound driver**. No ngdevkit
LGPL-3 CRT is linked. Its fixed BIOS cartridge-recognition words/register layout
follow the public-domain NeoGeo Development Wiki hardware documentation.
Old ngdevkit source downloads may remain in `.toolchain` as references; their
presence does not mean they are linked into a game.

## Local setup (Windows)

```powershell
& 'C:/Program Files/PyManager/python.exe' tools/bootstrap_console_sdks.py --n64-windows-toolchain
& 'C:/Program Files/PyManager/python.exe' tools/fetch_native_console_sdks.py
& 'C:/Program Files/PyManager/python.exe' tools/setup_n64_sdk.py
& 'C:/Program Files/PyManager/python.exe' tools/setup_dreamcast_sdk.py
& 'C:/Program Files/PyManager/python.exe' tools/setup_ngpc_windows.py
```

The generated KallistiOS environment file resolves its paths relative to its
own location, so moving the kit and the toolchain together keeps Dreamcast
builds working. Use `tools/setup_dreamcast_sdk.py --env-only` to rewrite it
without rebuilding KallistiOS, for example after changing `kallistios`,
`sh4_toolchain` or `dreamcast_arm` in `maco.config`.

All downloaded/built tools remain in `.toolchain/console-ports`: KallistiOS,
SH4/ARM tools, packaged libyaul/SH2/xorrisofs, libdragon/MIPS64 tools, img4dc,
source snapshots and archive inventories. Jaguar/Neo Geo reuse the existing
SGDK **generic m68k-elf compiler/binutils/libgcc**, not the Genesis runtime.
Neo Geo M1 assembly uses the local SjASM executable. No registry, global package
configuration, commercial BIOS or commercial game ROM installation is performed.

SDK keys in `maco.config`: `kallistios`, `dreamcast_env`, `sh4_toolchain`,
`dreamcast_arm`, `libyaul`, `yaul_sh_prefix`, `n64_inst`, `console_m68k_cc`,
`console_m68k_objcopy`, `console_m68k_libgcc`, `z80_asm`, `cdi4dc`, `xorrisofs`,
`ngpcraft`.
TTF/OTF conversion additionally needs configured Java 11+.
Dreamcast disc creation uses KOS's bootstrap template, the compiled scramble
utility, xorrisofs and CDI4DC. The bootstrap license is retained as BOOTLIC.TXT
inside the disc. CDI is Audio/Data MIL-CD: a console revision that supports
MIL-CD is required; producing an image is not a burn/real-console test.

The verified build host is Windows. Unix hosts need native cross compilers/SDKs
and active-host configuration overrides; downloaded Windows executables do not
run natively on Linux/macOS. Upstream SDK paths containing spaces may fail.
Source commits and pinned Git LFS hashes are recorded by the bootstrap scripts.
Mutable upstream nightly/N64 GCC URLs are cached with local SHA-256 inventories.

## Build

```powershell
.\macoc.exe --port dreamcast examples/platform/platform_game.maco build/exports/platform-dreamcast.elf
.\macoc.exe --port dreamcast examples/platform/platform_game.maco build/exports/platform-dreamcast.cdi
.\macoc.exe --port saturn examples/platform8bit/main.maco build/exports/platform8bit-saturn.cue
.\macoc.exe --port n64 examples/platform8bit/main.maco build/exports/platform8bit.z64
.\macoc.exe --port jaguar examples/platform8bit/main.maco build/exports/platform8bit.cof
# For the retained VM SDK/probe project (not the default native game):
.\macoc.exe --port jaguar examples/platform/platform_game.maco build/exports/legacy-jaguar.project
.\macoc.exe --port neogeo examples/platform8bit/main.maco build/exports/platform8bit_neogeo.zip
.\macoc.exe --port ngpc examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.ngc
```

An explicit `.pcode` output compiles without SDKs. `.project` prepares source
wrappers, P-code, converted resources, native Makefile, `project.mk` and capability
manifest without cross-linking; TTF conversion still needs Java. Project wrappers
reference this engine installation. Regenerate after moving it. Generated files
are overwritten, but unmanaged nonempty projects are rejected. Do not build the
same target concurrently. CPU, byte order and allocated ELF memory ranges are
checked before publication; failed tools do not replace published single files.

Saturn CUE needs its matching ISO. Neo Geo ZIP includes real program, font,
Z80 driver, ADPCM sample and sprite chips; its companion XML records chip sizes,
interleaving and CRC32/SHA-1 for MAME software-list use. A lawfully supplied BIOS
is needed to run it in a full Neo Geo emulator. Jaguar COFF is a RAM-loaded
homebrew program, not an encrypted retail-cartridge image.

## Resource and hardware limits

- Images: 24-bit BMP; noninterlaced 8-bit RGB/RGBA PNG; magenta/alpha transparency.
  Fonts: converted TTF/OTF atlases. Arbitrary scaling/text tinting is not provided.
- Maps: finite orthogonal JSON/TMJ, embedded/external JSON tilesets, spacing,
  margins, visible tile layers, horizontal/vertical/diagonal flips. Object layers
  are editor metadata. Compressed/grouped/offset/animated layers, TMX and mixed
  tile sizes are rejected. Nonzero visible tiles currently count as solid.
- Logical resource loading/unloading, scrolling/wrapping layers and fades are
  supported. ROM storage remains resident after logical unload.
- Neo Geo: up to 254 image palettes (15 opaque colors plus transparency each),
  65536 native sprite tiles, 380 strips/frame, 512-pixel maximum image height.
  Excess strips are dropped; hardware scanline limits still apply.
- WAV: 8/16-bit mono/stereo PCM, 1–48 kHz, downmixed to mono. No OGG/compressed WAV.
  N64/Dreamcast/Saturn mix up to eight voices; Jaguar resamples into its bounded
  low-rate stereo FIFO. Neo Geo resamples to 18518 Hz ADPCM-A, five effects plus
  looping music. Pause/resume is block-quantized on Neo Geo (about 28 ms).
  Its Z80 NMI queues escaped packets so YM address/data writes cannot be split by
  a second command; BIOS ROM-switch waits execute in sound RAM, not old ROM.
- Pool: 128 entities. Neo Geo code limit: 2048 instructions; others: 8192.
  Arrays/filesystem P-code loading remain outside this console subset.
- Integer `sin`, `cos`, `atan2`, `min`, `max`, `clamp`, `floor`, `ceil`, `abs`
  and `lerp` work in native AOT code without libm. Sine/atan2 LUTs are emitted
  into the generated game C only when the script calls a trigonometric function.
- AOT string services (`len`, `find`, `tonum`, `tostr`, `sub`, `split`,
  `format`) use one writable buffer per mutable string variable on the
  16/32-bit ports that define `MACO_USE_STRINGS`/`MACONDO_HAS_STRINGS`.
  Scripted tilemaps (`MACO_SCRIPT_MAP`) are implemented on GBA, Genesis, PS1,
  Dreamcast and N64; SNES still uses the static Tiled renderer. Dreamcast/N64
  keep a writable copy of the pre-rendered map image, so a cell edit is one
  16×16 blit and per-frame rendering is unchanged. GB/GBC use
  `MACO_MAP_OVERLAY`: a sparse patch table edits the preloaded Tiled map;
  `map_generate` is not available there. The build enables the script/overlay
  path only when the P-code contains `map_*` operations, so games without tile
  editing keep the previous renderer and RAM budget.
- The AOT exporter writes a `MACO_ENABLE_*` feature manifest into the target
  configuration. Optional math, strings, script maps, overlays and LUTs are
  compiled only when used. GBA/Genesis/PS1 use function/data sections plus
  `--gc-sections`; N64 and Dreamcast already discard unreferenced sections.
- Neo Geo Pocket Color: 512 shared 8x8 2bpp tiles, 16 four-colour background
  palettes and 16 sprite palettes, 64 hardware OAM entries (four per 16x16
  frame). The 160x152 view streams a 32-column ring of pre-rendered map columns.
  Audio uses two T6W28 tone channels through a 4 KiB Z80 driver; scores are RAM-only.
- Input: D-pad directions, A=FIRE (N64 also Z), START=ENTER, B=ESC. Jaguar uses
  PAUSE=ENTER and OPTION=ESC. Neo Geo Pocket Color maps A=FIRE, B=ESC and
  OPTION=ENTER. Clocks use SDK time or real VBlank interrupts.

## Save safety and capacity

`save_var`/`restore_var` use the shared MCS3 format: per-game identity, variable
name hash, type/length, endian-neutral numeric payloads and CRC16. Corrupt,
truncated, foreign-game, absent-device and full-capacity cases fail safely.
Unchanged values avoid redundant EEPROM writes. No driver automatically formats
a device or deletes another game's saves. EEPROM commit headers are written last;
an interrupted write is rejected rather than restored as corrupted variables.

Save identity is derived from the source path relative to the engine root (or
parent directory/name for external games). Moving/renaming the game may change
its save identity. File devices use per-game filenames. N64 declares EEPROM in
the Advanced Homebrew ROM Header and uses an eight-byte hardware read response.
Neo Geo reserves a BIOS backup shadow and writes only a matching BIOS-assigned
BRAM bank; AES uses the card BIOS. Missing/unformatted cards are not formatted.
Jaguar RAM-loader boards without a cartridge EEPROM cannot retain saves.

Device capacities are finite: e.g. Jaguar cannot hold a maximum-length 128-byte
string plus record metadata. Writes exceeding capacity are rejected without
replacing previous valid data. Save I/O is synchronous and may pause a frame or
stream. This is native save-device support, not a RAM-only persistence stub.

## Validation

```powershell
$env:MACO_TEST_COMPILER = (Resolve-Path macoc.exe).Path
$env:MACO_TEST_CC = (Resolve-Path .toolchain/mingw/mingw64/bin/gcc.exe).Path
& 'C:/Program Files/PyManager/python.exe' -m unittest discover -s tools -p 'test_console*.py' -v
& 'C:/Program Files/PyManager/python.exe' -m unittest tools.test_ngpc_ports -v
& 'C:/Program Files/PyManager/python.exe' tools/validate_console_ports.py --native --emulators
& 'C:/Program Files/PyManager/python.exe' tools/run_jaguar_probes.py
```

`build/exports/console-validation/` holds logs, binary hashes, measurements,
PPM/PNG frames and `report.json`. Optional software cores are installed into the
RetroArch `cores` directory by `tools/fetch_console_emulators.py`; the Z80 CPU
probe dependency comes from `tools/fetch_z80_probe.py` (pinned, zlib-licensed
floooh/chips).

Checks distinguish actual machine execution from cross-builds: N64 video/audio
and EEPROM save/reload; Jaguar raster/text/blitter/dissolve/clipping and PCM;
the actual assembled Neo Geo sound ROM executed on a Z80 CPU with YM register
latches; codec/container/CRC/resource-lifetime tests. A Z80 register probe is not
a complete YM2610 audio synthesizer or full Neo Geo system test. Dreamcast/Saturn/
Neo Geo full-system and all physical-hardware certification remain external
validation tasks, not claims made by these scripts.
