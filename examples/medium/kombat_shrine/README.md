# Kombat Shrine

Original 1 vs 1 retro arcade fighting game inspired by classic 1993 tournament fighters, built for **Macondo Game Engine** with native AOT compilation for **Game Boy (`gb`)**, **Neo Geo Pocket Color (`ngpc`)**, and **Super Nintendo (`snes`)**.

## Hardware Budgets

- **Simultaneous Entities:** Strictly **<= 8 active entities** on `gb` and `ngpc` (`MatchDirector` + `FighterP1` + `FighterCPU` + 1 `StrikeHitbox` per fighter + 1 `Projectile` per fighter + up to 1 `HitSpark`); up to 3 simultaneous `HitSpark` effects on `snes`/desktop.
- **Engine Type Slots:** `EngineSlot0..2` reserve legacy entity types 0..2 as never-spawned dummies. This disables the engine's built-in platformer physics / auto-pacer / coin updater on tilemap stages, so every fighter, hitbox, projectile and the match director are fully script-driven.
- **Static Arrays:** `p1_input_buf[16]` + `fighter_stats[16]` = 32 cells (within the 64-cell 8-bit AOT limit).
- **Graphics & Audio:** 16x16 sprites (2bpp 3-color + transparent on GB/NGPC, 4bpp on SNES), Tiled shrine arena maps, and `.m8t` tone SFX/music (converted to BRR on SNES). Desktop P-code builds share the SNES background at runtime: `make_assets.py` generates `config/script_maps.maco` (a scripted `map_create`/`map_set` mirror of `assets/maps/shrine_snes.json`) and Desktop loads the same `assets/snes/tiles.png` tileset. The generator also emits 24-bit BMP sprite copies (`assets/snes/*.bmp`, magenta transparency) because the SNES exporter packs BMP sprites; GB/NGPC maps place the arena floor and world-space fighter Y (`204`) through the native vertical camera offset so fighters render on the floor in view. HUD text is drawn dynamically inside `MatchDirector.ON_UPDATE` (never inside `FUNCTION` bodies, which the compiler treats as static HUD entries).
- **Persistence:** Consecutive tournament wins (`win_streak`) saved via `save_var(win_streak)` / `restore_var(win_streak)`.

## Controls

| Action | Game Boy / NGPC / SNES | Desktop |
| --- | --- | --- |
| Move / Crouch / Jump | D-Pad | Arrow Keys |
| Punch | `A` (`FIRE`) | `Z` / `Space` |
| Kick | `B` (`ESC`) | `X` |
| Block / Confirm | `START` (`ENTER`) | `Enter` |

- **Jump:** press `Up` on the ground; hold `Left`/`Right` while jumping for a diagonal jump. One `Punch`/`Kick` press per jump performs a **Flying Kick**.
- **Block:** hold `Enter`/`Start` while grounded. Blocked hits deal chip damage (1 HP) and prevent hitstun, except Viper's Spear which still pulls the blocker.
- **Crouch:** hold `Down`.

## Special Moves & Finishers

- **Uppercut:** `Down + Punch` (launches opponent skyward with a screen flash; 14 + bonus damage).
- **Sweep:** `Back + Kick` (7 + bonus damage; knocks down grounded opponents; Gorgon is immune and only takes brief hitstun).
- **Flying Kick:** `Punch` or `Kick` while jumping (once per jump, 8 + bonus damage).
- **Projectile (`Down -> Forward + Punch`):**
  - **Kaze:** Straight Fireball (10 damage, 3 px/frame).
  - **Viper:** Spectre Spear (8 damage, 4 px/frame, pulls stunned opponent toward you; still pulls through block).
  - **Frost:** Ice Orb (7 damage, 3 px/frame, freezes opponent in place for 75 frames).
  - **Gorgon:** Heavy Boulder (10 damage, 4 px/frame).
  - Opposing projectiles cancel each other in mid-air with a spark.
- **Shadow Rush (`Back -> Forward + Kick`):** High-speed forward dash strike (10 + bonus damage) with a hitbox that follows the dash.
- **FINISH HIM! / FATAL VICTORY:** On the deciding round (when P1 already owns one round), a KO by `cpu_hp <= 0` starts the dizzy **FINISH HIM!** window instead of ending the round. Land any strike or projectile before the timer expires to trigger **FATAL VICTORY**; if time runs out the round is still awarded to P1.

## Match Rules & Arcade Ladder

- Best-of-three rounds (first to 2 round wins), 99-second round timer.
- Time over awards the round to the fighter with more remaining HP (P1 wins ties).
- Four-stage arcade ladder: three rotating opponents followed by **Gorgon** as the final sub-boss/mirror boss. Consecutive match wins raise the saved `win_streak`.
- The CPU approaches, blocks incoming projectiles/attacks reactively, uses anti-air uppercuts, jump-in flying kicks, Shadow Rush, projectiles, and close-range punch/kick/sweep with aggression scaling per arcade stage.

## Compilation

```powershell
# Game Boy (160x144)
.\macoc.exe --port gb examples/medium/kombat_shrine/main.maco build/exports/kombat_shrine.gb

# Neo Geo Pocket Color (160x152)
.\macoc.exe --port ngpc examples/medium/kombat_shrine/main.maco build/exports/kombat_shrine.ngc

# Super Nintendo (256x224)
.\macoc.exe --port snes examples/medium/kombat_shrine/main.maco build/exports/kombat_shrine.sfc
```
