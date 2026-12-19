# Platform 8-bit — Penguin

The hero is now a walking penguin (black/white/orange, three opaque colours).
GBC/NES and Genesis also use native AOT. Dreamcast exports a self-boot CDI with
external disc resources. See [portable examples](../../../documentation/PORTABLE_EXAMPLES.md).

A colour platformer used to develop and test the native ports for Game Boy
Color, Master System, Game Gear, PC Engine, SNES, GBA, Jaguar, SG-1000 and
ColecoVision (it also runs on desktop). SG-1000/Coleco use the fixed TMS9918
palette and monochrome sprites; see the limits below.

- `main.maco`: hero (type 0, driven by the engine's platform physics), blobs
  (type 1), gems (type 2), the controller and title-screen actors.
- `make_assets.py` regenerates every asset: 16x16 sprites with at most three
  colours each, a 96x16 tileset whose 8x8 quarters use at most four colours
  (sky included), two 40x15 Tiled levels and the `.m8t` tones.

## Parallax background

Dreamcast, N64, Saturn and desktop have a free bitmap layer, so the example
draws **three independent cloud bands** with `draw_background(id, layer)`:
layer 2 is the far band (scroll/8), layer 1 the middle band (scroll/4) and
layer 0 the near band (scroll/2). `draw_sky()` re-applies the bands after any
`clear_scene()`, including when the player starts a run or returns from the
game-over screen. This keeps the sky alive after the main menu.

`make_assets.py` emits `assets/sky_far.png`, `assets/sky.png` (middle) and
`assets/sky_near.png` as transparent 320x56 strips. It also emits
`assets/level*_baked.json` variants with the same cloud cells baked into the single
Tiled layer. GB/GBC, NES, SMS, GG, PCE, SNES, PS1, GBA, Jaguar, SG-1000,
ColecoVision, MSX, Atari 8-bit/5200/7800, Lynx, C64, VIC-20, ZX Spectrum, CPC,
Apple II and BBC Micro use those baked maps: their hardware/bitmap budget has
one background layer, so the composition (clouds, platforms and floor) is
kept identical while the clouds scroll with the level. One bitmap layer is the
documented limit; Do not add `draw_background` calls to those targets.

For scripts, `draw_background(id)` keeps the historical single-layer
behaviour, and the optional second argument selects layers 0..3.

```powershell
python examples/beginner/platform8bitcolor/make_assets.py
.\macoc.exe --port gb examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.gb
.\macoc.exe --port gbc examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.gbc
.\macoc.exe --port nes examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.nes
.\macoc.exe --port pce examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.pce
.\macoc.exe --port gba examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.gba
.\macoc.exe --port jaguar examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.cof
.\macoc.exe --port sg1000 examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.sg
.\macoc.exe --port coleco examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.col
```

Use `--port gbc` for Game Boy Color. `--port gb` selects the `MACONDO_GB`
artwork in `assets/gb/`: four purpose-mapped DMG tones and a white sky for the
original monochrome Game Boy. Regenerate both palettes with `make_assets.py`.

Controls: D-pad to move, A/I/1 to jump, Start/Run/Pause (button 1 on Master
System) to start. SG-1000/Coleco now use pre-shifted tile phases for pixel-exact
scroll; the hardware sprites are still monochrome.

Audio is selected before compiling with `#if MACONDO_LOW_RESOURCE`: tones
`.m8t` for low-resource ports, PCM `.wav` for desktop/PS1/Dreamcast/N64/Saturn/
Neo Geo. `python tools/make_port_audio.py` regenerates the WAV companions.
See `documentation/PLATFORM_CONDITIONALS.md` and `documentation/NATIVE_CONSOLES.md`.
