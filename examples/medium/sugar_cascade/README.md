# Sugar Cascade

Original match-three puzzle for the Macondo native console ports. See
[GAMEPLAY.md](GAMEPLAY.md) for controls, scoring, special candies and platform
adaptations.

## Build

```powershell
python examples/medium/sugar_cascade/make_assets.py

.\macoc.exe examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.pcode

.\macoc.exe --port gb      examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gb
.\macoc.exe --port gbc     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gbc
.\macoc.exe --port nes     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.nes
.\macoc.exe --port sms     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.sms
.\macoc.exe --port gg      examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gg
.\macoc.exe --port pce     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.pce
.\macoc.exe --port gba     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.gba
.\macoc.exe --port genesis examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.bin
.\macoc.exe --port snes    examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.sfc
.\macoc.exe --port ngpc    examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.ngc
.\macoc.exe --port zx      examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade.tap
.\macoc.exe --port wii     examples/medium/sugar_cascade/main.maco build/exports/sugar_cascade_wii.dol
```

All commands above were build-verified locally. The NES export uses the
code-banked MMC3 profile and fits its fixed and banked windows.

## Resource selection

| Target group | Board rendering | Assets |
|---|---|---|
| GB | map overlay (30 patches) | `assets/gb/`, `assets/sweep_gb.png`, `board_*_gb.json`, `.m8t` |
| GBC, GG | map overlay (30 patches) | `assets/sweep_8bit.png`, `board_*_c8.json`, `.m8t` |
| SMS, NES | map overlay (30 patches) | `assets/sweep_8bit.png`, `board_*_sms.json` / `board_*_nes.json`, `.m8t` |
| NGPC, WonderSwan | full 6×5 map overlay (30 patches) | `assets/sweep_color.png` (opaque 3-colour overlay tiles), `board_*_ngpc/wswan.json`, `.m8t` |
| ColecoVision, SG-1000, MSX | full 6×5 TMS9918 map overlay (HUD rows 0–7) | `assets/sweep_tms.png` (18 simplified tiles), `assets/tms/` single-colour sprites, `board_*_tms.json`, `.m8t` |
| ZX Spectrum | full 6×5 map overlay (30 patches) | `assets/sweep_zx.png` (36 attribute tiles), `assets/zx/` single-ink sprites, `board_*_zx.json`, `.m8t` |
| Lynx | cursor-following 3×2 sprite window | `assets/sweep.png`, `board_*_lynx.json`, `.m8t` |
| PCE, GBA, Genesis, SNES | full 6×5 sprite board | `assets/sweep.png` (SNES: `sweep_snes.png`), `board_*.json`, `.m8t` |
| Desktop | ornate 16-tile HD backdrop + glossy HD sprites | `assets/hd/`, `assets/sweep_hd.png`, `assets/fonts/default.ttf`, `.wav` |
| Wii / native framebuffer ports | pre-rendered Tiled board + full 6×5 colour sprites | `assets/sweep.png`, `assets/maps/board_*.json`, colour sprites, `.wav` |

Wii, GameCube, NDS, 3DS, Switch, PS2, PSP, Xbox, Android, MS-DOS, PortMaster
and WebAssembly use the default full-board branch. Sprite order for cursor and
selection overlays follows the native framebuffer painter order.

## Constants and modules

- Sprites: `SPR_CURSOR` 10, `SPR_SELECT` 11, `SPR_POP` 12, striped/wrapped/jelly
  badges 13–16, candy sprites 17–22 and `SPR_BOMB` 23. Desktop loads the
  five-tone `assets/hd/` versions; consoles use the three-colour `assets/`
  set (or `assets/gb/` on DMG). ColecoVision/SG-1000/MSX load uniform-colour
  `assets/tms/` silhouettes so the TMS9918 exporter picks bright colours.
  ZX Spectrum loads single-ink `assets/zx/` silhouettes; solid cursor/select
  masks are rendered as inverse-video attribute blocks that preserve the
  underlying candy colour and silhouette.
- Tiles: `assets/sweep.png` (4 tiles), `sweep_gb.png` / `sweep_8bit.png`
  (18 tiles, hardware palettes), `sweep_color.png` (18 opaque-background
  overlay tiles for NGPC/WonderSwan), `sweep_tms.png` (18 simplified periodic
  TMS9918 tiles), `sweep_zx.png` (36 single-ink tiles: slot/frame/wall/floor,
  six candies, jelly variants plus striped/wrapped variants), `sweep_snes.png`
  (4 tiles) and the desktop `sweep_hd.png` (16 tiles: recessed slot, bevelled
  gold frame corners/edges, two wallpaper and counter variants, sparkle and
  heart accents).
- Tile/map IDs: `TILE_SWEEP` 30, `MAP_BOARD_1` 31, `MAP_BOARD_2` 32.
- Audio: PCM targets use effects 1–4 (swap, match, invalid, clear) and music 1;
  low-resource targets share effect 1 (`sfx.m8t`) and music 1 (`theme.m8t`).
- Board geometry (`BOARD_COLS`, `BOARD_ROWS`, `BOARD_CELLS`, `BOARD_MAP_X/Y`,
  `BOARD_SX/SY`, `CELL_DX/DY`, `SPR_OFF`, `VIEW_W/H`, `CAM_BASE`), HUD positions
  and level moves/targets (`MOVES_LEVEL_1/2`, `TARGET_LEVEL_1/2`) are named
  constants in `config/constants.maco`.

Modules:

- `config/board_state.maco`: 30 cell globals and all game state.
- `entities/board_workers.maco`: `BoardSetup` (levels, deadlock check, gravity
  and refill), `BoardScanner` (match scanning, special creation, win/lose) and
  `BoardPopper` (special detonation, jelly clearing and scoring). The deadlock
  check reuses `test_swap` / `cell_has_match` from `flow/board.maco` so every
  legal swap (including diagonal completions, bombs and special pairs) is
  recognised, and planted pairs preserve jellies/specials without creating an
  immediate match.
- `entities/controller.maco`: title/play input, swap resolution and all HUD,
  board and message rendering.
- `entities/slots.maco`: reserves entity slot 0 (`SlotPlayer`).
- `flow/board.maco`: `swap_cells`, `clear_marks` and desktop tilemap setup.
- `flow/input.maco`, `flow/scenes.maco` and `entities/cursor.maco`: layout
  notes only; their logic lives in the controller/worker entities to keep the
  NES 8 KiB banked helper slots small.

## Verification

| Target | Result |
|---|---|
| Desktop P-code | compiled |
| GB / GBC | native ROMs (map-overlay board) |
| SMS / GG / PC Engine | native ROMs (map overlay / sprite board) |
| GBA / Genesis / SNES | native ROMs |
| NGPC | native `.ngc` (full 6×5 map-overlay board) |
| WonderSwan | native `.ws` (full 6×5 map-overlay board) |
| ColecoVision | native `.col` (full 6×5 TMS9918 board, 29,913 B ROM) |
| NES | native MMC3 code-banked ROM (fits fixed/pinned windows) |
| ZX Spectrum | native `.tap` (32,132 B; full 6A-5 map-overlay board, 30 patches) |
| Wii | native `.dol` (devkitPPC/libogc), booted and played in Dolphin 2609b |

Wii smoke result: title screen, stage start, D-pad cursor movement, swaps,
jelly matches, cascades, HUD updates and `STAGE CLEAR` were observed in
Dolphin 2609b; the 48 kHz AESND dump contained non-silent music. ZX Spectrum
smoke result (Fuse libretro): title screen, Enter start, QAOP-style cursor
movement, inverse-video cursor/selection highlight, valid swaps, jelly
clearing, cascade combo scoring and HUD updates were observed from the native
`.tap`. Physical hardware, save devices and the other native console targets
were not hardware-tested.
