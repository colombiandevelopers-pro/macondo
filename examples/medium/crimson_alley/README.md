# Crimson Alley

Original 2.5D belt-scrolling street beat 'em up inspired by **Double Dragon (NES)**, built for **Macondo Game Engine** (Game Boy, Neo Geo Pocket Color, Super Nintendo and Desktop P-code).

## Gameplay

- **Belt-scroll brawling:** move in 8 directions on the 2.5D street lane, advance right between waves, and clear each ambush wave to unlock the camera and reveal the next **GO ->** marker.
- **NES-style combat:** punch combos, kicks, jump kicks, knockdowns, hit-stop, brief invulnerability on wake-up, hit sparks and pitched tone/WAV sound effects.
- **Weapons & pickups:** defeat bat-carrying thugs to pick up and swing the **baseball bat** (4 heavy knockdown swings), pick up and throw the **throwing knife**, and grab the healing **apple** dropped before the boss.
- **Enemy roster:** **Williams** (punch / bat), **Linda** (fast whip / knife) and the boss **Abobo** (high health, heavy punch and telegraphed shoulder charge). Enemies flank on both sides of the player and drop their carried weapon when defeated.
- **Four waves:** two Williams, then Williams/Linda/Williams, then twin Lindas/Williams, and finally Abobo with two escorts.

## Hardware Budgets

- **Simultaneous Entities:** Maximum 8 active entities on `gb` and `ngpc` (`WaveDirector`, `Player`, up to 2 `Enemy` actors, up to 2 `WeaponItem` pickups/projectiles, and up to 2 `AttackHitbox` sparks/hitboxes); up to 4 simultaneous `Enemy` actors on `snes`/desktop.
- **Engine type reservation:** `WaveDirector` is type 0 (camera anchor); dummy `SlotEnemy`/`SlotItem` reserve engine types 1 and 2 so the legacy platform auto-pacer never moves the player or game actors. Real actors use types 3+.
- **Static Arrays:** `wave_data[32]` + `wave_lock_x[4]` = 36 cells (within the 64-cell 8-bit AOT limit); 60 total variables including arrays (within the 64-variable limit).
- **Graphics & Audio:** 16x16 sprites (2bpp 3-color + transparent on GB/NGPC, 4bpp on SNES/Desktop), 40x15 Tiled alley map, `.m8t` tone SFX/music (synthesized to BRR on SNES, PCM WAV on desktop).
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
# Game Boy
.\macoc.exe --port gb examples/medium/crimson_alley/main.maco build/exports/crimson_alley.gb

# Neo Geo Pocket Color
.\macoc.exe --port ngpc examples/medium/crimson_alley/main.maco build/exports/crimson_alley.ngc

# Super Nintendo
.\macoc.exe --port snes examples/medium/crimson_alley/main.maco build/exports/crimson_alley.sfc

# Desktop P-code
.\macoc.exe examples/medium/crimson_alley/main.maco examples/medium/crimson_alley/main.pcode
```
