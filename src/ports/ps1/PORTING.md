# PlayStation Port — Overview

Status: **experimental native AOT**. The normal PSn00bSDK target builds a bootable `.cue`/`.bin` image from generated C/native code, with no embedded P-code or VM. Start maps to ENTER, Cross/Circle to FIRE, and the D-pad to the direction keys; input is sampled once per frame.

## Graphics and maps

Sprites and backgrounds are converted from 24-bit BMP to 16-bit GPU textures (magenta is transparent). They share VRAM with framebuffers and fonts; a load fails if the currently resident images do not fit. Sprite flips and color fades are supported, with fades approximated by PS1 semitransparency and temporal dithering. Declared TTF/OTF fonts are rasterized at build time into printable ASCII glyphs, with text colors. Characters outside ASCII are replaced with `?`; games without a declared font use the SDK debug font. Font conversion requires Java 11 or later, configured as `java` in `maco.config`.

Tiled rendering supports up to six uncompressed orthogonal 16x16 tile layers, multiple embedded or external tilesets, horizontal/vertical/diagonal tile flips and hidden collision layers. Tileset images must be noninterlaced 8-bit RGB/RGBA PNG; `solid` properties determine collision. Infinite maps, object layers, offsets, opacity and other tile sizes are not implemented. The VM's platform movement, scrolling and level transitions still assume the example's 640x240 world and two levels; this is not yet a general-purpose Tiled runtime.

## On-demand assets

Converted texture, Tiled map and audio data live in `TEXTURES.DAT`, `MAPS.DAT` and `AUDIO.DAT` on the disc, not as embedded arrays in the executable. `load_resource(type, id)` reads the asset synchronously from CD; `unload_resource` releases VRAM/SPU allocation and map RAM, while shared tile textures use reference counts. Temporary read buffers are freed after GPU/SPU transfer. Other declared assets are automatically loaded unless an explicit `load_resource` for that type and ID appears in the P-code. `resource_loaded(type, id)` reports failures, including absent disc, RAM, VRAM or SPU exhaustion. Reads may pause the game. Keep the CD inserted and distribute both `.cue` and `.bin`.

## Memory cards

`save_var` and `restore_var` use a one-block file on the memory card in slot 1, with a filename derived from the source game's path. The file contains named, typed variables and a checksum; an invalid existing save is not overwritten. Saving is synchronous and may briefly pause the game. Missing or full cards are ignored; there is no in-game error/status UI. Changing the source path changes the save identity. Do not remove the card while saving. The implementation was exercised in DuckStation using an isolated test card; it has not been tested on physical hardware.

## Audio

Declared `sound` and `music` assets are converted at build time from nonempty 8/16-bit mono or stereo PCM WAV files (up to 44100 Hz) into mono SPU ADPCM. OGG and MP3 are also accepted as source files when FFmpeg is on PATH or `MACONDO_FFMPEG` points to it; they are decoded on the host and resampled only when above 44100 Hz. Downmixing and ADPCM encoding can change quality; original compression cannot be retained. Music loops on its own voice; sound effects use the other 23 voices. Each individual encoded sample must fit in the available 512 KiB SPU RAM after the reserved area. Simultaneously loaded samples must fit together; a failed load can be retried after unloading another asset. Native OGG/MP3 decoding and streaming music are not supported.

## Build

Configure PSn00bSDK, CMake, Ninja, Python and (when needed) Java as described in `BUILDING.md`. Use SDK binaries compatible with the host. For example:

```text
macoc --port ps1 examples/platform/platform_game.maco platform-example-ps1.cue
```

The build scripts generate native C events, metadata headers and three sector-aligned resource archives before invoking CMake.
