# SNES Port

Status: **playable experimental port**, now compiled to native code.

`macoc --port snes game.maco game.sfc` translates the script's P-code ahead of
time into C (`tools/native_aot.py`) and links it with the shared native
runtime (`src/ports/native/maco_core.c`) and the SNES platform layer in
`src/ports/snes_native`. No P-code interpreter is linked. If the script uses
an instruction the translator does not support, the build prints a warning and
falls back to the previous P-code VM port in this directory.

With the platform example the native build runs at a steady 60 FPS in Mesen 2
(about 45-50 % of the frame spent in game logic and rendering); the VM build
reached roughly 8-9 FPS. See `documentation/NATIVE_CONSOLES.md`.

## Build

From the repository root, with the PVSnesLib toolchain installed:

```text
macoc --port snes examples/platform/platform_game.maco platform-example.sfc
macoc --port snes examples/platform8bit/main.maco platform8bit.sfc
```

The build converts the declared sprites, platform maps, bitmap backgrounds and
WAV or `.m8t` audio before linking. Configure PVSnesLib and its host tools as
described in `BUILDING.md`. Both `tools/build_snes.ps1` and
`tools/build_snes.sh` invoke the shared build driver.

## Native port (`src/ports/snes_native`)

- 512 KiB LoROM with 2 KiB battery-backed SRAM (`save_var`/`restore_var`).
- Mode 1: BG1 holds the Tiled level, pre-rendered at build time into
  deduplicated 8x8 tiles (`tools/make_snes_native_level.py`) and scrolled by
  hardware; BG2 shows `draw_background` bitmaps; BG3 holds text with a drop
  shadow; actors are 16x16 OAM sprites.
- The 320x240 virtual screen is mapped to 256x224 with lookup tables.
- Non-blocking fades (brightness written in the NMI handler).
- Audio uses a small SPC700 driver (`spc/driver.asm`, assembled at build time
  with wla-spc700). All BRR samples are uploaded once at boot; music plays on
  voice 0 (looping) and effects on voice 1. WAV and `.m8t` sources are
  converted to 8 kHz BRR; the samples must fit the SPC700's 63 KiB.

## VM fallback (`src/ports/snes`)

- 4 MiB SNES LoROM with 2 KiB battery-backed SRAM.
- Native P-code VM execution with SNES-sized limits.
- 16x16 4bpp OAM sprites and one or two 40x15 single-layer Tiled platform maps.
- Up to four BMP backgrounds, downsampled to 256x224 and quantized to 16 colors.

## Limitations

- Bitmap backgrounds must be uncompressed 24-bit BMPs at least 256x224. They
  are downsampled and quantized to 16 colors; in the native port each one may
  use at most 256 unique tiles (8 KiB).
- Platform maps: orthogonal 16px tiles, one uncompressed tile layer, 40x15
  cells and an external tileset of 16x16 tiles in a PNG.
- Text uses a built-in 5x7 font; custom font assets are ignored.
- `stop_sound_effects()` does nothing; stopping music keys off the music voice.
