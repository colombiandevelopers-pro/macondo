# Sugar Cascade

Original match-three puzzle for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, scoring and platform adaptations.

## Build

```powershell
python examples/medium/sugar_cascade/make_assets.py

.\macoc.exe examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.pcode

.\macoc.exe --port gb      examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gb
.\macoc.exe --port gbc     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gbc
.\macoc.exe --port sms     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.sms
.\macoc.exe --port gg      examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gg
.\macoc.exe --port pce     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.pce
.\macoc.exe --port gba     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gba
.\macoc.exe --port genesis examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.bin
.\macoc.exe --port snes    examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.sfc
.\macoc.exe --port ngpc    examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.ngc
```

All commands above were build-verified locally. The NES export is intentionally
not listed: the script's unrolled board helpers overflow the NES fixed 8 KiB
helper bank. Every other verified 8/16-bit target builds.

## Resource selection

| Target group | Board rendering | Assets |
|---|---|---|
| GB, GBC | map overlay (30 patches) | `assets/sweep_gb.png`, `board_*_gb.json`, `.m8t` |
| SNES, PCE, NGPC | text window (4×3 / 4×2 / 3×2) | `assets/sweep[_snes].png`, `board_*.json`, `.m8t` |
| SMS, GG, GBA, Genesis | full text board | `assets/sweep.png`, `board_*.json`, `.m8t` |
| Desktop | full text board | colour assets, `default.ttf`, `.wav` |

## Constants and modules

- Sprite ID 10: selection frame.
- Tile/map IDs: `TILE_SWEEP` 30, `MAP_BOARD_1` 31, `MAP_BOARD_2` 32.
- Audio: shared low-resource effect 40, music 50; PCM targets use effects 40–43.
- Board geometry (`BOARD_COLS`, `BOARD_ROWS`, `BOARD_X`, `BOARD_Y`), HUD
  positions, level targets and move limits are all named constants.

Gameplay lives in `flow/board.maco` (cell storage, matching, gravity, fill),
`flow/input.maco` (cursor and swap requests), `flow/scenes.maco` (levels and
goals), `entities/cursor.maco` and `entities/controller.maco`.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled |
| GB / GBC | native ROMs (map-overlay board) |
| SMS / GG / PC Engine | native ROMs (text board / window) |
| GBA / Genesis / SNES | native ROMs |
| NGPC | native `.ngc` (3×2 window) |
| NES | not supported (fixed helper bank overflow) |

Emulator behaviour and physical hardware are not certified by this example.
