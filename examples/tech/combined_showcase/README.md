# Basic Mode 7 Showcase

A minimal technical demo of Macondo's Mode 7 functions, based on the
`examples/hard/maco_kart` scene setup. It shows the three core ingredients of a
Mode 7 scene: a rotating perspective floor, a parallax sky, and rotating
world-space sprites projected onto that floor.

All source comments are in English.

## What it demonstrates

- `VIDEO_MODE_MODE7` + `set_layer_affine(0, zoom, zoom, cam_a, cam_x, cam_y)`
  rotate, translate and zoom the 512x512 ground plane (`assets/floor.bmp`).
- `draw_background(BG_SKY, 1)` + `set_layer_scroll(1, sky_scroll, HORIZON_Y)`
  draw the sky strip above the horizon and pan it with the camera heading.
- `draw_sprite_ex` with a hand-written perspective projection (`mode7.maco`)
  places six spinning sprites (compasses and gems) with ground shadows, scaled
  by distance and drawn far-to-near with a small painter's-algorithm sort.

## Controls

| Key | Action |
| --- | --- |
| `LEFT` / `RIGHT` | Rotate camera heading (manual mode) |
| `UP` / `DOWN` | Zoom the affine floor (`set_layer_affine` scale) |
| `A` | Toggle the automatic camera orbit |
| `START` | Reset camera angle, zoom and orbit |

The automatic orbit is active on start, so the scene animates without input.

## Build and run

From the repository root:

```powershell
.\macoc.exe examples\tech\combined_showcase\main.maco examples\tech\combined_showcase\main.pcode
.\macorun.exe examples\tech\combined_showcase\main.pcode
```

SNES export (requires PVSnesLib in `.toolchain`):

```powershell
.\macoc.exe --port snes examples\tech\combined_showcase\main.maco build\tech_combined_snes.sfc
```

The SNES build uses `assets/sky_snes.bmp` (256x224 panorama) and the same
512x512 tile-friendly floor; hardware OBJ sprites ignore `draw_sprite_ex`
scale/rotation, so sprite rotation is a desktop-only visual effect.

## Regenerating the assets

All BMPs are generated with the Python standard library (no Pillow required):

```powershell
python examples\tech\combined_showcase\make_assets.py
```

## Files

- `main.maco` - entry point, module order and `WORLD` setup.
- `config/constants.maco` - asset IDs and projection constants.
- `config/assets.maco` - platform-specific `ASSET` declarations (paths are
  relative to `main.maco`).
- `config/state.maco` - global variables and script arrays.
- `render/mode7.maco` - `project_point()`, `draw_world_sprites()` and
  `draw_scene()`.
- `entities/controller.maco` - `Mode7Demo` entity: object placement, camera
  and input.
- `make_assets.py` - procedural generator for the six BMPs in `assets/`.
