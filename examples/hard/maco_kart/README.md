# Super Maco Kart (Mode 7 animal kart racer)

A Super Mario Kart-style Mode 7 racer built with Macondo that runs on the
desktop P-code runtime and exports to SNES.

## Features

- Pseudo-3D Mode 7 circuit with a chase camera, panoramic sky and 24-waypoint
  capsule track collision (`VIDEO_MODE_MODE7`, `set_layer_affine`,
  `set_layer_scroll`).
- Four original animal racers: **Zorro** (player), **Rana**, **Conejo** and
  **Pingui** (CPU), each with a kart sprite, shadow and boost flames.
- 5-lap race with starting grid, live positions, lap counter, race timer,
  best-lap tracking and a final standings screen with finish times.
- Coins (up to 10, each adds top speed), respawning item boxes with an item
  roulette, and four power-ups: Mushroom boost, Star invincibility, Banana
  peel and Green Shell.
- Two boost pads, red/white curbs, off-road slowdown and a hand-drawn 512x512
  circuit with pond, trees and mushrooms.
- Hop / power-slide drifting with charge-based mini-turbo and tyre smoke.
- Title screen with logo and controls, READY?/3/2/1/GO! countdown, HUD bar,
  animated item box icon and bottom-right minimap with racer markers.
- Chiptune music plus separate coin / boost / hit / item / beep / lap / finish
  sound effects on desktop (low-resource ports alias them to `chime.m8t`).

## Controls (desktop)

| Key | Action |
| --- | --- |
| `UP` / `W` | Accelerate |
| `DOWN` / `S` | Brake / reverse |
| `LEFT` / `RIGHT` / `A` / `D` | Steer |
| `SPACE` / `Z` / `X` / `C` | Use held power-up |
| `Q` / `E` | Hop and hold to power-slide; release for a mini-turbo |
| `ENTER` | Start / restart race |

## Controls (SNES)

| SNES button | Action |
| --- | --- |
| D-pad up/down | Accelerate / brake-reverse |
| D-pad left/right | Steer |
| A / B / X | Use held power-up |
| L / R | Hop; hold while steering to power-slide, release for mini-turbo |
| Start | Start / restart race |

## Build and run

From the repository root:

```powershell
.\macoc.exe examples\tech\combined_showcase\main.maco examples\tech\combined_showcase\main.pcode
.\macorun.exe examples\tech\combined_showcase\main.pcode
```

SNES export (requires PVSnesLib in `.toolchain`):

```powershell
.\macoc.exe --port snes examples\tech\combined_showcase\main.maco build\mario_kart.sfc
```

The exported ROM was checked in RetroArch with both the `bsnes` and `snes9x`
cores: title screen, countdown, Mode 7 perspective track, sky, HUD, coins,
item boxes and all four animal karts render correctly during a race.

SNES differences from desktop: output is 256x224 with 16/32 px OBJ sprites
instead of 48 px karts, the mode 7 track uses a 512x512 tile-friendly variant
of the circuit, and title/result overlays use the text layer instead of the
desktop bitmap panels. The SNES game loop is also slower than desktop because
all race logic runs on the 65816 CPU.

## Regenerating the assets

All pixel art and sound effects are procedural and generated with the Python
standard library (no Pillow required):

```powershell
python examples\tech\combined_showcase\make_assets.py
```

`make_assets.py` defines the circuit centerline and prints the 24 waypoints
used by `data/track_data.maco` (`wdata[...]`). If you change the track shape,
update the waypoint table there from the generator output. It also generates
the trimmed SNES variants under `assets/snes/`.

## Files

- `main.maco` - entry point: includes the modules in order, defines `WORLD`
  and provides the low-resource fallback scene.
- `config/constants.maco` - asset IDs and all gameplay tuning constants
  (timers, speeds, drift, rubber banding, boost pads, pickups, hazards, depth
  buckets).
- `config/assets.maco` - platform-specific `ASSET` declarations (paths are
  relative to `main.maco`'s directory).
- `config/state.maco` - global variables (63 variables, engine limit 64).
- `data/track_data.maco` - `init_track_data()`: waypoints, coins, ? boxes and
  hazard slot initialization.
- `gameplay/` - ordered function modules: `01_race_setup.maco` (RNG and race
  reset), `02_camera.maco` (road test, camera, Mode 7 projection),
  `03_items.maco`, `04_karts.maco` (player and CPU drivers),
  `05_physics.maco`, `06_pickups.maco`, `07_hazards.maco` (hazards, bumps and
  rankings).
- `render/01_scene.maco` - depth-bucketed world rendering; `render/02_hud.maco`
  - HUD, countdown, title and results overlays.
- `entities/controller.maco` - `RaceController` game loop.
- `make_assets.py` - generates every BMP sprite/background and WAV sound in
  `assets/` plus the SNES assets in `assets/snes/`.
- `assets/` - generated sprites, music and sound effects.
