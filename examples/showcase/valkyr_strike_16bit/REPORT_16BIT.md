# Reporte de Arquitectura 16-bit en Macondo y Diseño de `VALKYR STRIKE 16-BIT`

Fecha: 2026-12-31  
Objetivo: Auditar los **15 ports clasificados como 16-bit** en `src/compiler/platform_preprocessor.h`, documentar cómo explotar al máximo el hardware real y las capacidades del runtime nativo/intérprete de cada consola (desde micros de 16-bit con VRAM/RAM muy limitadas hasta los buques insignia como SNES, Mega Drive y Neo Geo), y diseñar el showcase adaptativo de código único **`examples/showcase/valkyr_strike_16bit/`**.

---

## 1. Inventario Completo de Ports 16-bit (15/99 destinos)

Fuente: `src/compiler/platform_preprocessor.h` (`platform_bits[] == 16`), `tools/target_profiles.py`, `tools/build_port.py`, `tools/build_native_genesis.py`, `tools/build_console_ports.py`, `tools/build_phase1_ports.py`, `tools/build_phase3_ports.py`, `tools/build_phase4_ports.py`, `tools/build_phase5_ports.py`, `tools/build_level3_ports.py`, `tools/build_level4_ports.py`, `tools/build_level5_ports.py` y `tools/build_nano.py`.

| # | Port | Pantalla lógica (`CAM_Y`) | Entidades | Celdas array | Audio | Pipeline / Backend real | Características HW / Restricciones clave |
| ---: | --- | --- | ---: | ---: | --- | --- | --- |
| 34 | `intv` | 320×240 (Nano) | **4 tipos** | 0 | Nano | `build_nano.py` (CP1610) | **4 variables**, sin `CALL`, sin `MOVE_*`, sin `DRAW_SPRITE`, sin arrays/strings/mapas. Requiere `fallback_scene.maco`. |
| 96 | `vsmile` | 320×240 (Nano) | **8 tipos** | 0 | Nano | `build_nano.py` (μ'nSP) | **16 variables**, soporta `CALL` y `DRAW_SPRITE`, sin arrays/strings. Requiere `fallback_scene.maco`. |
| 50 | `ti99` | **256×192** (`24`) | 32 | 1024 | `.m8t` SN94624 | `build_phase5_ports.py` (TMS9900 + TMS9918A) | **16 KiB ROM paginada (2×8K)** + **32 KiB RAM compartida**, 4 sprites/línea, **máx. 15 tiles 8×8 únicos por tercio** en Graphics II (`sector1_ti99.json`). Sin `MACO_HAS_HW_*`, `script_map=0`. |
| 25 | `wswan` | **224×144** (`96`) | **16** | 1024 | `.m8t` PSG | `plat_wswan.c` (V30MZ) | **Único 16-bit con `MAP_OVERLAY`** (tiles destructibles en VRAM). Dual plano HW `SCR1`/`SCR2` (`set_layer_scroll`), `set_window`, `set_audio_pan`. Sin strings, sin BG bitmap, sin blend/mosaic/HDMA/reverb, save solo RAM. |
| 4 | `genesis` | **320×224** (`16`) | 32 | 1024 | `.m8t` FM/PSG | `plat_genesis.c` (SGDK 68000 + YM7101) | **HScroll por línea/banda** (`FX_SPLIT_SCROLL`, `FX_RASTER_WAVE`, `FX_SKY_GRADIENT`), `VDP_setHilightShadow` (`BLEND_SHADOW`), `VDP_setWindowHPos/VPos`, **YM2612 pan estéreo** (`0x80`/`0x40`/`0xC0`), `script_map` (w≤192), save SRAM. Sin `mosaic`, sin `reverb`, sin `sprite_ex` (sin Mode 7). |
| 84 | `pico` | **320×224** (`16`) | 32 | 1024 | `.m8t` PSG | `plat_genesis.c` (`MACO_PICO`) | Mismo VDP/runtime que Mega Drive (cartucho máx. 4 MiB), **sin chip FM YM2612** (sin `audio_pan` estéreo). Sin SSF Mode 7. |
| 70 | `segacd` | **320×224** (`16`) | 32 | 1024 | `.m8t` FM/PSG | `build_phase1_ports.py` + `plat_genesis.c` | Payload 68000 + `ASSETS.BIN` cargado en **256 KiB Word RAM** (`0x200000`). Requiere assets compactos para no desbordar Word RAM. |
| 5 | `snes` | **320×240** (`256×224` 1:1) | 32 | **4096** | `.wav` → BRR SPC700 | `snes_native/src/platform.c` (65C816 + PPU + SPC700) | **Buque insignia FX 16-bit**: **BG2 bitmap real** (`draw_background`, ≤256 tiles 4bpp / 8 KiB), `FX_SPLIT_SCROLL`/`FX_RASTER_WAVE`, `BLEND_ADD/SUB/ALPHA`, **`REG_MOSAIC`**, `set_window`, **SPC700 reverb (`APU1=0x7E`)** y pan L/R, SRAM save. Audio máx. **63 KiB BRR**. Mapas estáticos (`snes_unscaled: true` evita explosión de tiles). Sin `sprite_ex`. |
| 11 | `neogeo` | 320×240 (`0`, HW 320×224) | 32 | **512** | `.wav` ADPCM-A | `build_console_ports.py` + `plat_console.c` (68000 + LSPC2) | **BG + `start_scroll` + `set_layer_scroll` + `set_layer_affine`**. Sprite engine masivo (96/línea). Presupuesto de arrays **512 celdas**, `script_map=0`. Sin `draw_sprite_ex` efectivo (`#if !defined(MACONDO_NEOGEO)` en `plat_console.c`). |
| 69 | `neogeocd` | 320×240 (`0`) | 32 | **512** | `.wav` ADPCM-A | `build_phase1_ports.py` + `plat_console.c` | ISO9660 CUE/BIN. Límites: **1 MiB PRG**, **1 MiB PCM**, **4 MiB SPR**. Arrays **512 celdas**, `script_map=0`. |
| 71 | `atarist` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `build_phase1_ports.py` + `plat_console.c` (68000) | Disquete `.st` de **720 KiB**, `script_map=0`. `draw_sprite_ex` omitido en `plat_console.c`. |
| 61 | `x68000` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `build_phase3_ports.py` + `plat_console.c` (68000) | Disquete `.xdf` de **1232 KiB** (auto-spill si >832 KiB RAM embebida), `script_map=0`. `draw_sprite_ex` omitido en `plat_console.c`. |
| 94 | `pc98` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `build_level4_ports.py` + `plat_console.c` (i386/80286) | Disquete `.hdm` de **1232 KiB** (auto-spill a RAM extendida si >508 KiB RAM convencional), `script_map=0`, perfil AOT `amiga` 4bpp. |
| 95 | `supracan` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `build_level5_ports.py` + `plat_console.c` (68000) | Cartucho ROM máx. 4 MiB, **60 KiB work RAM** + 4 KiB stack. Define los **10 `MACO_HAS_HW_*`**. `script_map=0`, perfil AOT `amiga` 4bpp. |
| 58 | `cdi` | 320×240 (`0`) | 32 | 1024 | `.wav` PCM | `build_phase4_ports.py` + `plat_console.c` (68000 CD-RTOS) | Green Book Mode-2 Form-1 `.cue/.bin`, `script_map=0`, `VIDEO_MODE`/`LAYER_SCROLL`/`LAYER_AFFINE`/`SPRITE_EX`. |

---

## 2. Hallazgos Críticos (Divergencias Preprocesador vs Runtime)

Al cruzar `src/compiler/platform_preprocessor.h` con los builders reales (`build_*.py`) y `src/ports/native/*.c` aparecen 6 divergencias clave que el código portable debe gestionar explícitamente:

1. **`MACONDO_HAS_SCRIPT_MAPS` sobre-reporta soporte en varios 16-bit**: `platform_preprocessor.h` lo deja en `1` para `neogeocd` (69), `segacd` (70), `atarist` (71), `x68000` (61), `pc98` (94), `supracan` (95), `cdi` (58) y `ti99` (50), pero sus builders fijan `MACO_SCRIPT_MAP 0` (y `ti99`/`supracan` rechazan un script que use mapas dinámicos). Solo `desktop`, `genesis`, `pico` y `segacd` compilan `script_map` real (y `wswan` usa `MAP_OVERLAY`).
2. **`draw_sprite_ex` se descarta en `plat_console.c` para `neogeo`, `neogeocd`, `atarist` y `x68000`**: línea 1824 de `src/ports/native/plat_console.c` tiene `#if !defined(MACONDO_NEOGEO) && ... && !defined(MACONDO_NATIVE_ATARIST) && ... && !defined(MACONDO_NATIVE_X68000)`. Nuestro macro `VS_USE_SPRITE_EX` evita llamadas inútiles en esos destinos.
3. **`genesis`/`pico`/`segacd` no exponen `draw_background` ni `mosaic` ni `reverb`**: aunque `platform_preprocessor.h` activa `MACONDO_HAS_BACKGROUND=1` para Mega Drive, el runtime `plat_genesis.c` gestiona el cielo/parallax mediante HScroll y `maco_gen_sky_tiles` (Mode 7), no un bitmap arbitrario `draw_background`. Además `MACO_PICO` omite `MACO_HAS_HW_AUDIO_PAN`.
4. **`neogeo` y `neogeocd` tienen presupuesto de arrays de 512 celdas** (no 1024 como `genesis`/`atarist`/`x68000`/`pc98`/`supracan`/`cdi`).
5. **`snes` requiere `snes_unscaled: true` en mapas Tiled y ≤256 tiles 4bpp por fondo**: sin `snes_unscaled: true`, el reescalado nearest-neighbor multiplica los tiles 8×8 únicos y desborda VRAM; además SPC700 limita todos los audios a **63 KiB BRR**.
6. **`ti99` y `intv`/`vsmile`**: `ti99` tiene `MACONDO_PLATFORM_BITS == 16` pero usa el VDP TMS9918A de 8 bits (15 tiles únicos por tercio, 4 sprites/línea, 16 KiB ROM en 2 bancos), mientras `intv` y `vsmile` usan el intérprete Nano (`build_nano.py`), requiriendo `fallback_scene.maco`.

---

## 3. Estrategia para Explotar el Hardware al Límite con un Solo Script

### Técnicas de fondos, scroll y sprites
1. **Parallax adaptativo según el VDP real (`VS_PARALLAX_*`)**:
   - **Bitmap dual (`VS_PARALLAX_BITMAP`)**: `desktop`, `snes` (BG2 4bpp PPU real con ≤256 tiles), `neogeo`, `neogeocd`, `atarist`, `x68000`, `pc98`, `supracan`, `cdi` cargan dos franjas (`sky_far.png` + `sky_mid.png`: cielo atardecer-índigo con nubes estratificadas, luna dorada y torres de la fortaleza). En `neogeo` y `desktop` además se activa `start_scroll` continuo.
   - **Dual-plane HW (`VS_HW_LAYER_SCROLL`)**: `wswan` desplaza `SCR1`/`SCR2` por registro I/O; `genesis`/`pico`/`segacd` desplazan `BG_A`/`BG_B` y añaden **HScroll split/wave real** vía `set_hdma_effect`.
   - **Raster HDMA (`VS_USE_HDMA`)**: en Sector 1 `FX_SPLIT_SCROLL` separa la banda del cielo del bastión inferior; en Sector 2 `FX_RASTER_WAVE` ondula el calor del reactor.
2. **Sub-pools en arreglos globales (0 slots de entidad)**:
   - Balas aliadas (`pb_*`), balas enemigas (`eb_*`), chispas (`sp_*`) y ascuas ambientales (`em_*` en escritorio/tier máximo) se almacenan en arreglos `int[]` y se renderizan con `draw_sprite_world()`, dejando **100% de los slots de entidad** para caballeros, guivernos, gemas y jefe:
     - `ti99`: 0 arrays (1 disparo escalar, ultra-compacto para 16 KiB ROM / 32 KiB RAM)
     - `wswan` (`16` ent): 6 PB / 4 EB / 4 chispas / 0 ascuas
     - `neogeo`/`neogeocd` (`512` celdas): 8 PB / 6 EB / 6 chispas / 0 ascuas
     - `genesis`/`pico`/`segacd`/`atarist`/`x68000`/`pc98`/`supracan`/`cdi` (`1024` celdas): 12 PB / 8 EB / 8 chispas / 0 ascuas
     - `snes` (`4096` celdas): 14 PB / 10 EB / 10 chispas / 4 ascuas
     - `desktop`: 16 PB / 12 EB / 12 chispas / 8 ascuas
3. **Jefe gigante pintado en el mapa de tiles (0 sprites de casco)**:
   - En Sector 2 (*Citadela Core*), el **Acorazado Valkyr** completo vive en `sector2.json`; únicamente el núcleo pulsante (`CoreEye`) consume un slot de entidad y un sprite (rotado/escalado con `draw_sprite_ex` donde el runtime lo aprovecha).
4. **Terreno destructible adaptativo (`VS_USE_DESTRUCTIBLE`)**:
   - Los pilones de energía (`tile_id == 8`) se destruyen al impacto tanto en `genesis`/`pico`/`segacd`/`desktop` (`MACO_SCRIPT_MAP`) como en **`wswan` (`MACO_MAP_OVERLAY`)**, generando chispas, *hitstop*, puntaje y sonido estéreo.
5. **Post-procesado y audio posicional por capacidad**:
   - `set_blend`: `BLEND_SHADOW` (Highlight/Shadow real en Mega Drive/Pico/Sega CD) y `BLEND_SUB`/`BLEND_ADD` en SNES/PC-98/Super A'Can/Desktop.
   - `set_mosaic`: *hitstop* de impacto real en `snes` (`REG_MOSAIC`), `pc98`, `supracan`, `desktop`.
   - `set_window`: visor/compuerta de calor real en Sector 2 en `wswan`, `genesis`, `pico`, `segacd`, `snes`, `pc98`, `supracan`, `desktop`.
   - `set_audio_pan`: estéreo real según posición respecto a la cámara en `wswan`, `genesis`, `segacd`, `snes`, `pc98`, `supracan`, `desktop`.
   - `set_reverb`: eco de cámara del reactor en `snes` (SPC700 echo buffer real), `pc98`, `supracan`, `desktop`.
   - `save_var` / `restore_var`: récord persistente en `genesis`, `snes`, `neogeo`, `neogeocd`, `atarist`, `x68000`, `pc98`, `supracan`, `cdi`, `desktop`.
6. **HUD responsivo (`MACO_UI_*`)**:
   - Se adapta a `224×144` (`wswan`), `256×192` (`ti99`), `256×224` (`snes` 1:1), `320×200` (`atarist`/`x68000`/`pc98`/`supracan`), `320×224` (`genesis`/`pico`/`segacd`) y `320×240` (`neogeo`/`neogeocd`/`cdi`/`desktop`).

---

## 4. Diseño de Juego: **VALKYR STRIKE 16-BIT**

- **Directorio**: `examples/showcase/valkyr_strike_16bit/`
- **Estructura**:
  - `main.maco` — punto de entrada único con `#if` para Nano (`fallback_scene.maco`), `VS_TI99` (ultra-ligero) y Tiers 1..3 (completo).
  - `config/hardware_caps.maco` — matriz de capacidades verificadas contra los builders y backends.
  - `entities/player.maco` — física, salto, volteo, estela de impulso y disparo hacia el sub-pool.
  - `entities/enemies_and_pickups.maco` — `Knight` (patrulla), `Wyvern` (vuelo senoidal), `Gem` (runa coleccionable) y `CoreEye` (núcleo del jefe).
  - `entities/director.maco` — FSM (`title`/`playing`/`game_over`/`victory`), parallax, sub-pools, FX raster/blend/mosaic/window/reverb/pan y HUD responsivo con telemetría `free_entities()`.
  - `make_assets.py` — generador de arte pixel-art original (16×16 BMP con alto contraste), tileset `tiles.png`/`tiles.tsj` (con `tile 8` destructible), `sector1.json`/`sector2.json` (con `snes_unscaled: true`), `sector1_ti99.json` (≤15 tiles 8×8/tercio), `sky_far.png`/`sky_mid.png` (compactos ≤256 tiles 4bpp para SNES) y audio `.m8t`/`.wav` original.
- **Controles**:
  - `LEFT` / `RIGHT`: correr y girar
  - `A`: saltar / confirmar
  - `B`: disparar *Lance Bolt*
  - `START`: iniciar / reiniciar

---

## 5. Resultados de Pruebas Visuales y de Gameplay (Escritorio vs 3 Consolas al Azar)

Selección aleatoria reproducible de 3 consolas 16-bit (`random.sample(ports, 3)`): **`genesis`**, **`atarist`**, **`cdi`**.

| Plataforma | Resolución | Emulador / Runtime | Visual | Gameplay & Audio |
| --- | --- | --- | --- | --- |
| **Desktop** | `320×240` | `macorun.exe --frames 90` | 19 assets cargados sin warnings en 1 atlas `512×512` (4 MiB peak). | `exit 0`, 1,664 instrucciones P-code (`38,242 B`). |
| **`genesis`** | `320×224` | `genesis_plus_gx_libretro.dll` | Tras corrección: HUD nítido **`S 400  H 4  L 1  T2  E 24`**, sin tearing ni tonos magenta; sprites y tiles alineados. | Arranque con `START`, salto/disparo y colisiones verificados (**`S` subió a `400`** y `E` pasó de `22` → `24`). Audio peak `2,116` (título) / `5,168` (juego). |
| **`atarist`** | `320×200` | `hatari_libretro.dll` | `64,000` píxeles activos (100% frame). Cielo atardecer-índigo, estrellas, luna dorada reposicionada bajo el título, HUD **`S 0  H 4  L 1  T2  E 22`**. | Transición título → juego (`Y`), movimiento del jugador con sprite `player_boost`, enemigos y gemas activos. Audio peak `17,310` / `17,314`. |
| **`cdi`** | `768×280` (pal/fb) | `same_cdi_libretro.dll` | `215,040` píxeles activos (100% frame). Título (`fade_in`) y juego en cielo azul limpio, HUD **`S 0  H 4  L 1  T2  E 22`**, sprites nítidos. | Arranque (`A`, `Y`), movimiento derecha (`RIGHT`) y disparo (`B`). Audio peak `4,095` / `4,095`. |

### Hallazgos y correcciones aplicadas durante las pruebas
1. **`TILE_COLORS` en `make_assets.py`**: `asset_utils._tile_rows()` añade el canal alfa `(255,)` automáticamente; usar tuplas RGBA de 4 elementos producía 5-tuplas y `invalid PNG data`. Corregido a tuplas RGB de 3 elementos (`'.': None`).
2. **Desalineado/tearing del HUD en Mega Drive (`genesis_play.png` → `genesis_play2.png`)**:
   - En `plat_genesis.c` y `snes_native/src/platform.c`, `FX_SPLIT_SCROLL(p1, p2)` usa **`p1 = scroll_px` y `p2 = split_y`** (estaban invertidos).
   - Además, en stock VDP Genesis, el HUD comparte el plano `BG_A` con el tilemap, de modo que `set_layer_scroll(0, ...)` y `set_hdma_effect(...)` desplazan el texto superior. Se limitó `set_layer_scroll(1, ...)` en `VS_GEN_FAMILY` y se reservó `VS_USE_HDMA` para los targets con plano de texto independiente (`snes`, `pc98`, `supracan`, `desktop`).
3. **Color de `bullet_e` en paletas de 16 colores**: el borde púrpura `(192, 64, 240)` se acercaba a magenta tras la cuantización de Genesis. Cambiado a carmesí oscuro `(168, 24, 56)`.
4. **Legibilidad del título en `atarist_title.png` → `atarist_title2.png`**: la luna dorada en `(248, 56)` rozaba la `T` final de `VALKYR STRIKE 16BIT`. Reubicada en `(272, 92)`.
5. **Orden de `draw_parallax` en `plat_console.c`**: se documentó que las imágenes con `height >= 240` se dibujan *detrás* del mapa de tiles y las de `height < 240` *encima* (`draw_parallax` corre tras `draw_map`).

---

## 6. Matriz de Exportación Verificada — 15/15 (100%)

Todas las exportaciones generadas desde un único `examples/showcase/valkyr_strike_16bit/main.maco`:

| # | Port | Archivo | Tamaño | Tiempo | Tier / Perfil |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `genesis` | `genesis.bin` | 131,072 B | 2.6 s | Tier 2 · SGDK 32 ent, `script_map`, Highlight/Shadow, YM2612 pan |
| 2 | `snes` | `snes.sfc` | 524,288 B | 10.7 s | **Tier 3** · 256×224 `snes_unscaled`, BG2 parallax, HDMA, Blend, Mosaic, Window, SPC700 reverb+pan |
| 3 | `pico` | `pico.bin` | 131,072 B | 2.8 s | Tier 2 · SGDK 32 ent, sin YM2612 pan |
| 4 | `segacd` | `segacd.cue` + `.bin` | 72 B (+ 401,408 B) | 1.5 s | Tier 2 · ISO9660 + Word RAM safe |
| 5 | `neogeo` | `neogeo.zip` (+ `.neo`/`.xml`) | 28,825 B (+ 724,992 B) | 3.3 s | Tier 2 · 512 arr, BG + `start_scroll` + ADPCM |
| 6 | `neogeocd` | `neogeocd.cue` + `.bin` | 74 B (+ 1,013,760 B) | 3.2 s | Tier 2 · 512 arr, ISO9660 |
| 7 | `wswan` | `wswan.ws` | 131,072 B | 11.5 s | **Tier 1** · 16 ent, 224×144, dual `SCR1/2`, HW window, pan, `MAP_OVERLAY` |
| 8 | `intv` | `intv.int` | 4,096 B | 0.3 s | Nano · `fallback_scene.maco` (CP1610) |
| 9 | `ti99` | `ti99.bin` | 16,384 B | 4.6 s | **Tier 0** · TMS9900 2×8K banked, `sector1_ti99.json` |
| 10 | `cdi` | `cdi.cue` + `.bin` | 69 B (+ 5,821,200 B) | 2.6 s | Tier 2 · Green Book Mode-2 Form-1 |
| 11 | `x68000` | `x68000.xdf` | 1,261,568 B | 2.0 s | Tier 2 · Disquete 1232 KiB |
| 12 | `atarist` | `atarist.st` | 737,280 B | 1.6 s | Tier 2 · Disquete 720 KiB |
| 13 | `pc98` | `pc98.hdm` | 1,261,568 B | 4.1 s | Tier 2 · Disquete 2HD + full HW FX |
| 14 | `supracan` | `supracan.bin` | 272,628 B | 2.1 s | Tier 2 · Cartucho 68000 + full HW FX |
| 15 | `vsmile` | `vsmile.bin` | 131,072 B | 0.3 s | Nano · `fallback_scene.maco` (μ'nSP) |

**Total: 15 / 15 (100%) consolas de 16-bit exportadas correctamente.**

---

## 7. Depuración Profunda de Scroll y Gameplay (Escritorio + Genesis + SNES + Atari ST)

Tras las pruebas interactivas se diagnosticaron y corrigieron **6 problemas raíz** que impedían percibir el scroll y el gameplay con claridad:

1. **Orden de `spawn()` vs `type ID` en `macoc` ([main.maco](main.maco)):** `macoc` asigna `type 0` al **primer `spawn()`**, no a la primera declaración `ENTITY`. Como `vs_start_game` invocaba `spawn(Director, 0, 0)` antes que `spawn(Player, ...)`, `Director` recibía la física/cámara (`scroll_x` fijo en `0`) y `Player` actuaba como `type 1` (patrulla automática de enemigo). Al reordenar a `Player=0`, `Knight=1`, `Gem=2`, `Director=3`, `Wyvern=4`, `CoreEye=5`, el jugador controla su movimiento/salto y la cámara sigue al jugador con suavidad en todas las consolas.
2. **IDs 0-based en `tiles.tsj` ([make_assets.py](make_assets.py)):** `solid_ids=(1, 2, 5, 8, 9)` marcaba el suelo `gid 1` (`id 0`) como **no sólido** y las columnas de fondo `gid 3` (`id 2`) como sólidas, provocando que el jugador con gravedad real cayera dentro de la fila inferior (`row 14`). Corregido a `solid_ids=(0, 1, 4, 7, 8)`.
3. **HUD fijo en Mega Drive (`BG_B`):** `plat_genesis.c` dibuja el texto del HUD en `BG_B` y el tilemap en `BG_A`. Llamar `set_layer_scroll(1, cam_x / 2, 0)` desplazaba el HUD fuera de la pantalla. Se deshabilitó `set_layer_scroll` en `VS_GEN_FAMILY`, dejando `BG_A` scrolling por hardware y `BG_B` completamente fijo.
4. **Desincronización de `FX_SPLIT_SCROLL` / `FX_RASTER_WAVE` en Escritorio y SNES:**
   - `hal_raylib.c` invierte `(split_y, shift)` respecto a Genesis/SNES y recorta todo el frame incluyendo HUD y sprites; además `start_scroll(sprite, SPR_SKY_FAR, ...)` superponía un segundo cielo.
   - `snes_native/src/platform.c` aplica `FX_SPLIT_SCROLL` a `BG1HOFS` (tilemap) y no a `BG2` (cielo).
   - Corregido: `set_layer_scroll(1, cam_x / 2, 0)` en SNES mueve **`BG2HOFS`** (parallax real sin desincronizar `BG1`), y Sector 2 usa `FX_SKY_GRADIENT` (`COLDATA`).
5. **Visibilidad del nivel, jefe y guía visual:**
   - Pilones destructibles (`tile 8`) reubicados en plataformas elevadas opcionales para que el camino principal fluya sin muros indestructibles en las consolas sin `script_map`/`map_overlay`.
   - Salida de Sector 1 abierta como **Portal luminoso** (sin pared en col 39), con marcas alternadas en el suelo y siluetas de ciudadela en `sky_far.png` (`41` tiles 8×8) para que el scroll sea inconfundible.
   - Desactivada la ventana negra (`VS_USE_WINDOW=0`) en Sector 2 para mantener visible al jefe gigante; eliminadas las partículas `em_*` que reutilizaban `SPR_SPARK_1` y parecían explosiones en el cielo.
   - Añadida señal `>>` al inicio de Sector 1 y spawns en `y=200` (a ras de suelo para `Player` y `Knight`).
6. **Re-verificación frame a frame + re-exportación 15/15 (38 s):**
   - **Genesis (`fixed_gen_150/230/310.png`):** scroll horizontal fluido centrado en `Player`, HUD `S 0 → S 200 → S 300`, `E 22 → E 23` completamente fijo y nítido.
   - **SNES (`fixed_snes_180/280/400.png`):** parallax real `BG1` + `BG2` (luna y siluetas lejanas moviéndose respecto a torres), `S 0 → S 200`, sin desincronización ni chispas falsas.
   - **Atari ST (`fixed_st_2600.png`):** `Player` y `Knight` apoyados en el suelo, indicador `>>`, siluetas lejanas, marcas de piso y HUD fijo `S 0 H 4 L 1 T2 E 22`.
   - **Desktop (`macorun.exe`):** `exit 0`, 19/19 assets cargados sin warnings ni tearing.


