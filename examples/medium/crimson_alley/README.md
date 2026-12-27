# Crimson Alley

Original 2.5D belt-scrolling street beat 'em up inspired by **Double Dragon (NES)**, built for **Macondo Game Engine** (Game Boy, Game Boy Color, NES, Master System, Game Gear, PC Engine, SG-1000, ColecoVision, MSX, Neo Geo Pocket Color, Super Nintendo and Desktop P-code).

## Gameplay

- **Belt-scroll brawling:** move in 8 directions on the 2.5D street lane, advance right between waves, and clear each ambush wave to unlock the camera and reveal the next **GO ->** marker.
- **NES-style combat:** punch combos, kicks, jump kicks, knockdowns, hit-stop, brief invulnerability on wake-up, hit sparks and pitched tone/WAV sound effects.
- **Weapons & pickups:** defeat bat-carrying thugs to pick up and swing the **baseball bat** (4 heavy knockdown swings), pick up and throw the **throwing knife**, and grab the healing **apple** dropped before the boss.
- **Enemy roster:** **Williams** (punch / bat), **Linda** (fast whip / knife) and the boss **Abobo** (high health, heavy punch and telegraphed shoulder charge). Enemies flank on both sides of the player and drop their carried weapon when defeated.
- **Four waves:** two Williams, then Williams/Linda/Williams, then twin Lindas/Williams, and finally Abobo with two escorts.

## Hardware Budgets

- **Simultaneous Entities:** Maximum 8 active entities on every 8-bit target (1 `WaveDirector`, 1 `Player`, up to 2 `Enemy` actors, up to 2 `WeaponItem` pickups/projectiles, and at most 1 `AttackHitbox` hitbox + 1 impact spark). All spawns check `free_entities()` and roll back counters if the pool is full. Up to 4 simultaneous `Enemy` actors on `snes`/desktop.
- **Engine type mapping:** `WaveDirector` is type 0 (camera anchor); `SlotEnemy`/`SlotItem` blueprints keep engine types 1 and 2 reserved (they are not spawned, leaving all 6 remaining slots available on 8-bit targets). Real actors use types 3+.
- **Static Arrays:** `wave_data[32]` + `wave_lock_x[4]` = 36 cells (within the 64-cell 8-bit AOT limit); 61 total variables including arrays (within the 64-variable limit).
- **Graphics & Audio:** 16x16 sprites (GB 4-shade monochrome, 4bpp color on GBC/GG/SMS/PCE/NGPC and on NES/SNES/Desktop; bright single-colour silhouettes on the TMS9918 family). Each 8-bit target gets a camera-aligned 40x15 Tiled alley map (rows selected for its `MACO_CAM_Y`: 160x144 GB/GBC/GG, 160x152 NGPC, 256x192 SMS/SG-1000/ColecoVision/MSX, 256x224 PCE, 256x240 NES). 8-bit targets use one `.m8t` SFX + one `.m8t` music asset; SNES uses the full tone set, Desktop PCM WAVs.
- **HUD & text:** Compact HUD (HP/SC/LF + weapon + GO) uses at most 8 text draws so it fits the NES and TMS9918 8-entry queues. NES draws its HUD on fixed row 1 only (row-1 col 31 stays free for the sprite-0 split).
- **Persistence:** High score saved via `save_var(high_score)` / `restore_var(high_score)`.

## Controls

| Action | Game Boy / NGPC / SNES | Desktop |
| --- | --- | --- |
| Move (2.5D Lane) | D-Pad | Arrow Keys |
| Punch / Combo / Use Weapon | `A` (`FIRE`) | `Z` / `Space` |
| Kick / Throw (in Grapple) | `B` (`ESC`) | `X` |
| Jump (Air Kick with `A` or `B`) | `A + B` (`FIRE + ESC`) | `Z + X` |
| Start / Restart | `START` / `OPTION` (`ENTER`) | `Enter` |

## Unlockable Moves (XP / Tech Levels)

- **Level 1 (0 XP):** Punch-Punch-Kick combo, Kick, Bat swing, Knife throw.
- **Level 2 (100 XP):** 3-hit **Uppercut** finisher (`A -> A -> A`) and powered **Jump Kick**.
- **Level 3 (250 XP):** stronger **Cyclone Kick** and **Grapple** stunned enemies (Williams / Linda) for **Knee Strikes** (`A`) or **Shoulder Throw** (`B`) that sends the enemy sliding to bowl over other enemies. Abobo is immune to front grapples.

## Compilation

```powershell
# 8-bit targets
.\macoc.exe --port gb examples/medium/crimson_alley/main.maco build/exports/crimson_alley.gb
.\macoc.exe --port gbc examples/medium/crimson_alley/main.maco build/exports/crimson_alley.gbc
.\macoc.exe --port nes examples/medium/crimson_alley/main.maco build/exports/crimson_alley.nes
.\macoc.exe --port sms examples/medium/crimson_alley/main.maco build/exports/crimson_alley.sms
.\macoc.exe --port gg examples/medium/crimson_alley/main.maco build/exports/crimson_alley.gg
.\macoc.exe --port pce examples/medium/crimson_alley/main.maco build/exports/crimson_alley.pce
.\macoc.exe --port sg1000 examples/medium/crimson_alley/main.maco build/exports/crimson_alley.sg
.\macoc.exe --port coleco examples/medium/crimson_alley/main.maco build/exports/crimson_alley.col
.\macoc.exe --port msx examples/medium/crimson_alley/main.maco build/exports/crimson_alley.rom
.\macoc.exe --port ngpc examples/medium/crimson_alley/main.maco build/exports/crimson_alley.ngc

# Super Nintendo
.\macoc.exe --port snes examples/medium/crimson_alley/main.maco build/exports/crimson_alley.sfc

# Desktop P-code
.\macoc.exe examples/medium/crimson_alley/main.maco examples/medium/crimson_alley/main.pcode
```

> SG-1000/ColecoVision/MSX use the TMS9918 native runtime (256x192, direct-pixel 32x24 text, top 8 rows reserved for HUD/title text); SG-1000/ColecoVision builds may use automatic Sega Mapper/MegaCart banking when they exceed 32 KiB. On SMS/Coleco/SG-1000/MSX controllers there is no dedicated Start button: button 1 / fire starts the game (and the MSX runtime also maps fire 1 to Start).
