# Frost Summit

Original vertical-climbing retro action game styled as a full tribute/clone of *Ice Climber* (1985), built with **Macondo Game Engine** (`.maco` AOT & P-code compilation) for **Desktop (`256x240`)**, the **8-bit family** (**Game Boy (`gb`)**, **Game Boy Color (`gbc`)**, **NES (`nes`)**, **Master System (`sms`)**, **Game Gear (`gg`)**, **PC Engine (`pce`)**, **SG-1000 (`sg1000`)**, **ColecoVision (`coleco`)**, **MSX (`msx`)**, **Neo Geo Pocket Color (`ngpc`)**), the **32-bit consoles** (**Game Boy Advance (`gba`)**, **PlayStation (`ps1`)**, **Sega Saturn (`saturn`)**, **Atari Jaguar (`jaguar`)**), and **Sega Genesis (`genesis`)**, **Super Nintendo (`snes`)**.

## Controls

| Action | Desktop | Game Boy / GBC / GG / NGPC | NES / SMS / SG-1000 / ColecoVision / MSX | GBA / Genesis / SNES |
| --- | --- | --- | --- | --- |
| Move / Mountain Select | Left / Right (`A` / `D`) | D-Pad / Stick | D-Pad | D-Pad |
| Jump (Upward Mallet) | Up / `W` / `X` | Up / `B` | Up / `B` | Up / `B` |
| Mallet Swing (Ground & Air) | `Z` / Space | `A` | `A` | `A` |
| Start / Confirm | Enter / `Z` / Space | Start / Option / `A` | Start / `A` | Start / `A` |

## Mountains & Block Types

- **Mountain Select (`1..8`, Endless Loop `9+`):** Pick any of **8 handcrafted mountains** from the title screen (`LEFT` / `RIGHT`), each with a unique 8-floor climbing layout, tiered Bonus Peak, and featured stolen vegetable (Eggplant, Carrot, Cabbage, Golden Corn):
  1. **Beginner Peak:** Classic breakable cyan ice floors and side-cave wrap corridors.
  2. **Permafrost Ridge:** Thick 2-hit permafrost blocks (`BLOCK_HARD`) and staggered stone pillars.
  3. **Conveyor Glacier:** Alternating left/right diagonal-striped conveyor belts (`BLOCK_CONV_L` / `BLOCK_CONV_R`).
  4. **Twin Chasms & Cloud Bridges:** Wide mid-mountain sky chasms bridged by drifting clouds.
  5. **Fortress Crags:** Indestructible stone ceilings (`BLOCK_ROCK`) with narrow 2-hit ice shafts.
  6. **Mirror Blizzard:** Glazed low-friction slippery shelves (`BLOCK_SLIP`) bordered by conveyor belts.
  7. **Sky Spire:** Twin ice towers interleaved with high-altitude cloud floors.
  8. **Devil's Summit:** Full *Ice Climber* gauntlet mixing conveyors, 2-hit frost, rock baffles, and cloud chasms.
- **Alpine Cliff & Cave Maps:** Framed by icy vertical cliff walls, side cave portals where Topis emerge and Popo wraps horizontally across the mountain, starry night skies, and snow-peak silhouettes.

## Gameplay & Classic Hazards

- **Mallet Physics & Corner Forgiveness:** Jump beneath overhead blocks to shatter ice (`+10 pts`, flying ice shards) or crack 2-hit permafrost into regular ice, with automatic hole-centering corner forgiveness and 2-foot edge landing.
- **Topi:** Patrols floors and sprints into the nearest side cave whenever it spots a broken hole, emerging to push a fresh replacement ice block (`SPR_TOPI_PUSH`) back into the gap (`+400 pts` when bonked or dropped).
- **Nitpicker:** Swoops from upper mountain caves and dives diagonally toward the climber (`+800 pts` when swatted).
- **Forming & Falling Icicles:** Shimmer under ceiling blocks before detaching and accelerating downward; can be smashed mid-air with the mallet (`+200 pts`).
- **Polar Bear:** Lingering too long on a floor summons the upright Polar Bear in sunglasses and pink shorts, who struts out and stomps the mountain—shaking the screen and forcing the vertical camera upward by one full floor (`+500 pts` if bonked back).
- **40-Second Tiered Summit Bonus Stage:** Breaking onto Floor 8 clears all enemies and opens a multi-tier snow-ledge and moving-cloud ascent to collect stolen vegetables (`300..600 pts`) and leap into the **Condor's** talons at Row 15 (`+2000 + Time Bonus`). Falling during the Bonus Stage never costs a life—it tallies your veggies and advances to the next mountain!

## Hardware Budgets & Build Commands

- **Packed 16-Floor Grid:** Packs all 16 floors (`12x16 = 192` cells on Desktop/SNES/NES/SMS/SG-1000/ColecoVision/MSX/PCE, `11x16 = 176` on GBA, `16x16 = 256` on Genesis, `8x16 = 128` cells on GB/GBC/GG/NGPC) at 3 bits/cell inside `int floor_grid[64]` (`<= 64` words used).
- **Entity & Sprite Budget:** Locks horizontal scroll (`GameDirector` as Type 0) and stays strictly `<= 8` simultaneous entities/sprites and `<= 64` overlay patches on the 8-bit ports, while enabling smooth pixel-by-pixel vertical scrolling and ice-shard particle bursts on `gba`, `genesis`, `snes`, and Desktop.
- **8-bit Tile Overlays:** GB/GBC/GG/NGPC use the compact 160px mountain backdrop; NES, Master System, SG-1000, ColecoVision, MSX and PC Engine use the full-width 256px backdrop. On MSX the ROM exceeds 32 KiB and uses the ASCII8 MegaROM mapper (select the ASCII8 mapper in blueMSX/RetroArch or use an MSX emulator with auto MegaROM detection).
- **32-bit Consoles:** GBA uses the 240x160 hardware Tiled backdrop, while PlayStation, Saturn and Jaguar use a dedicated 320x240 20-column Tiled backdrop. Saturn reads GRAPHICS.BIN and AUDIO.BIN in big-endian SH-2 byte order; its HUD sits at y=8 to stay inside the standard 224-line Saturn overscan crop.

```powershell
python examples/medium/frost_summit/make_assets.py
.\macoc.exe examples/medium/frost_summit/main.maco examples/medium/frost_summit/main.pcode
.\macoc.exe --port gb examples/medium/frost_summit/main.maco build/exports/frost_summit.gb
.\macoc.exe --port gbc examples/medium/frost_summit/main.maco build/exports/frost_summit.gbc
.\macoc.exe --port nes examples/medium/frost_summit/main.maco build/exports/frost_summit.nes
.\macoc.exe --port sms examples/medium/frost_summit/main.maco build/exports/frost_summit.sms
.\macoc.exe --port gg examples/medium/frost_summit/main.maco build/exports/frost_summit.gg
.\macoc.exe --port pce examples/medium/frost_summit/main.maco build/exports/frost_summit.pce
.\macoc.exe --port sg1000 examples/medium/frost_summit/main.maco build/exports/frost_summit.sg
.\macoc.exe --port coleco examples/medium/frost_summit/main.maco build/exports/frost_summit.col
.\macoc.exe --port msx examples/medium/frost_summit/main.maco build/exports/frost_summit.rom
.\macoc.exe --port ngpc examples/medium/frost_summit/main.maco build/exports/frost_summit.ngc
.\macoc.exe --port gba examples/medium/frost_summit/main.maco build/exports/frost_summit.gba
.\macoc.exe --port ps1 examples/medium/frost_summit/main.maco build/exports/frost_summit_ps1.cue
.\macoc.exe --port saturn examples/medium/frost_summit/main.maco build/exports/frost_summit_saturn.cue
.\macoc.exe --port jaguar examples/medium/frost_summit/main.maco build/exports/frost_summit.cof
.\macoc.exe --port genesis examples/medium/frost_summit/main.maco build/exports/frost_summit.bin
.\macoc.exe --port snes examples/medium/frost_summit/main.maco build/exports/frost_summit.sfc
```
