# Reporte de Arquitectura 64-bit en Macondo y Diseño de `HYPERION CORE 64-BIT`

Fecha: 2026-12-31  
Objetivo: Auditar todos los **ports clasificados como `64-bit`** en `src/compiler/platform_preprocessor.h`, documentar las diferencias **reales** de sus backends C, GPU, audio, formato de píxel y almacenamiento persistente, y diseñar/implementar el showcase adaptativo de código único **`examples/showcase/hyperion_core_64bit/`**.

---

## 1. Inventario Completo de Ports 64-bit (11/99 destinos: 3 desktop + 8 consolas)

Fuente: `src/compiler/platform_preprocessor.h` (`platform_bits[] == 64`), `tools/target_profiles.py`, `tools/native_aot.py` (`HIGH_RES_ENTITY_CAPS`), `tools/build_console_ports.py`, `tools/build_devkit_ports.py`, `tools/build_next_ports.py`, `tools/build_phase3_ports.py`, `tools/build_phase4_ports.py`, `tools/build_port.py`, y los backends reales en `src/ports/<port>/`.

| ID | Port | Pantalla lógica → física | Entidades / Arrays | Formato píxel | Sprites HW (`console_hw_draw_sprite`) | Audio real | Persistencia (`storage.c`) | Toolchain / Salida |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 0–2 | `windows` / `linux` / `macos` | 320×240 (escalable Raylib) | 32767 / 4096 | RGBA32 | GPU Raylib (VM) | PCM WAV/OGG/MP3 | Archivo `.sav` | `macorun` + bundle |
| 7 | `dreamcast` | 320×240 → **640×480 bilinear** (Store Queues) | 200 / 4096 | `RGB565` | **PowerVR2 TA: 16 slots** (`64×64` ARGB1555, escala/flip/alpha/**rot 360°**; ignora `blend_mode`) | **AICA** 32 kHz estéreo (hilo KOS, ring 32 KiB) | **VMU** 2,048 B (CRC) | KallistiOS SH-4 (`.elf` / `.cdi`) |
| 9 | `n64` | 320×240 (triple buffer, `FILTERS_RESAMPLE`) | 200 / 4096 | `RGBA5551` | **RDPQ: 32 slots** (TMEM 4 KiB `64×32` chunks, escala/flip/alpha/**rot 360°**, + **Mode 7 RDP**) | **AI DMA** 32 kHz estéreo (ISR callback) | **EEPROM 4-kbit** 512 B (Joybus) | libdragon MIPS64 (`-mabi=o64`, `.z64`) |
| 37 | `portmaster` | 320×240 → dinámico (SDL2 + GLES2) | 200 / 4096 | `RGB565` | **GLES2: 32 slots** (`128×128` cache RGB565, escala/flip/alpha/**rot 360°**) | **SDL2** 22.05 kHz estéreo (cola hilo principal) | Archivo `saves/M*.SAV` | Zig `aarch64-linux-gnu.2.31` (`.zip`) |
| 43 | `switch` | 320×240 → **960×720 pillarbox** en 1280×720 | 200 / 4096 | `RGB565` | Ninguno (rasterizador CPU Cortex-A57) | **`audout`** 48 kHz estéreo (3×1024) | Tarjeta SD `*.SAV` | devkitA64 + libnx (`.nro`) |
| 44 | `ps2` | 320×240 → GS bilinear full display | 200 / 4096 | `BGR555` (`A1B5G5R5`) | **GS `gsKit`: 16 slots** (`64×64` CT16, 128 KiB VRAM, escala/flip/alpha; **`angle != 0` cae a SW!**) | **IOP `audsrv.irx`** 44.1 kHz (IRX embebido + SBV patch) | **Memory Card** `mc0:/MACONDO/MACONDO.SAV` | PS2DEV R5900 + xorrisofs (`.iso`) |
| 47 | `android` | 320×240 → EGL/GLES2 aspecto preservado | 200 / 4096 | `RGB565` | **GLES2: 32 slots** (`128×128` cache RGB565, escala/flip/alpha/**rot 360°**) | **OpenSL ES** 44.1 kHz estéreo (4×1024) | App-private `MACONDO.SAV` | Android NDK r30 + SDK (`.apk`) |
| 55 | `xbox360` | 320×240 → **960×720** en 1280×720 BGRA8 | 200 / 4096 | `RGB565` | Ninguno (rasterizador CPU Xenon + `VdSwap` fallback) | **`xsdk`** 48 kHz (layout 6 ch, front estéreo, hilo) | **STUB (`capacity == 0`)** | xsdk LLVM/PPC (`.xex`) |
| 63 | `ps3` | 320×240 → **RSX `TransferScale` 3×** en 720p/1080p | 200 / 4096 | `RGBA5551` | Ninguno (rasterizador CPU Cell PPU + RSX blit) | **CellAudio** 48 kHz float (32×256) | **HDD LV2** `/dev_hdd0/game/MACONDO00/USRDIR/*.SAV` | PS3DK PPU + RSX (`.self` / `.pkg`) |

> **Nota de clasificación**: `MACONDO_64BIT` agrupa la generación 64-bit / moderna en `platform_preprocessor.h`. Todos los 8 ports no-desktop comparten el mismo contrato AOT de alto presupuesto (`200` entidades, `4096` celdas de array, `HIGH_RES_CAPS` completo), pero sus implementaciones C de video, sprites HW, audio y guardado divergen significativamente.

---

## 2. Hallazgos Críticos de la Auditoría (Preprocesador vs Backends Reales)

Al leer `src/ports/*/backend.c`, `src/ports/*/storage.c` y `src/ports/native/plat_console.c` se descubrieron **5 divergencias reales** que deben resolverse en el propio script de Maco:

1. **`xbox360/storage.c` no persiste datos (`capacity == 0`)**: aunque `platform_preprocessor.h` activa `MACONDO_HAS_SAVE = 1` para `xbox360`, el backend actual es un stub que retorna `0`/`false`. Por eso el juego desactiva `save_var`/`restore_var` en `xbox360` con `HC_USE_SAVE`.
2. **PS2 GS (`src/ports/ps2/backend.c`) descarta rotación por hardware**: `console_hw_draw_sprite()` devuelve `0` cuando `angle != 0`, forzando el fallback por software en la CPU R5900. Al desactivar la rotación en PS2 (`HC_USE_ROTATE_EX = 0`) y pulsar escala/alpha con `angle = 0`, el halo del jefe se mantiene en la **ruta rápida por hardware del GS**.
3. **Capacidad finita de slots HW en Dreamcast/PS2 (`16`) vs N64/PortMaster/Android (`32`)**: el script dimensiona sus sub-pools y sprites simultáneos respetando esos topes para evitar desbordar VRAM/caches y caer a mezcla por software.
4. **`draw_scroll()` en `plat_console.c` comparte `scroll_x` con `draw_map()`**: activar `start_scroll()` sobre un tilemap desplaza la cámara y desincroniza visualmente el terreno respecto a la física. Por eso los 8 ports 64-bit usan **doble capa `draw_background()`** (`height < 240`, scroll automático `1/4×` y `1/2×` en `draw_parallax()`), reservando `start_scroll()` solo si no hay conflicto.
5. **`FX_SPLIT_SCROLL` (`type=4`) en `plat_console.c` desplaza la mitad inferior (terreno y jugador)** respecto a sus cajas de colisión; en su lugar el showcase emplea **`FX_SKY_GRADIENT` (`3`)** en el Sector 1 y **`FX_RASTER_WAVE` (`1`, amp `2`)** en el Sector 2, logrando atmósfera real sin desalinear colisiones.
6. **Orden de dibujo `draw_map` → `draw_parallax` en `plat_console.c`**: las tiras de parallax (`height < 240`) se dibujan después del tilemap, por lo que diseñar `sky_far.png` y `sky_mid.png` con altura `88 px` y mantener todos los bloques sólidos del mapa en `y >= 96` garantiza **cero oclusión** entre cielo, siluetas lejanas, bloques y sprites en las 8 consolas y escritorio.

---

## 3. Estrategia Adaptativa de Código Único (`HYPERION CORE 64-BIT`)

### Tiers internos dentro de la familia 64-bit (`config/hardware_caps.maco`)

| Tier | Consola(s) | Sub-pools (0 slots de entidad) | Celdas array | Oleada extra en S1 | `draw_sprite_ex` | Guardado |
| --- | --- | --- | ---: | --- | --- | --- |
| **T1 — Gen-5/6 Ajustado** | `dreamcast`, `n64` | `12 PB / 8 EB / 10 sparks / 6 embers` | ~126 | +2 Walkers, +1 Interceptor, +2 Cells | Escala + alpha + **rot 360°** (PVR2/RDPQ) | VMU / EEPROM |
| **T2 — Gen-6 GS Quad** | `ps2` | `16 PB / 10 EB / 12 sparks / 8 embers` | ~162 | +3 Walkers, +2 Interceptors, +2 Cells | Escala + alpha, **`angle = 0`** (GS HW) | Memory Card |
| **T3 — GLES2 Moderno** | `portmaster`, `android` | `20 PB / 14 EB / 16 sparks / 12 embers` | ~204 | +4 Walkers, +3 Interceptors, +3 Cells | Escala + alpha + **rot 360°** (GLES2) | Archivo / App |
| **T4 — Multi-Core HD & Desktop** | `switch`, `ps3`, `xbox360`, Desktop | `24 PB / 18 EB / 20 sparks / 16 embers` | ~252 | +5 Walkers, +4 Interceptors, +4 Cells | Escala + alpha + **rot 360°** (CPU 3× HD) | SD / HDD (**off en `xbox360`**) |

*(Se verifica también el límite `<= 8192` instrucciones P-code que valida `build_console_ports.py` para Dreamcast/N64.)*

### Características explotadas
- **Doble Parallax Real (`320×88`)**: `SPR_SKY_FAR` (planeta anillado + nebulosa, `1/4×`) y `SPR_SKY_MID` (torres orbitales con cielo transparente, `1/2×`).
- **Terreno Destructible por Script (`script_map`)**: celdas de energía `tile 8` destruibles con `map_get` / `map_set` / `map_set_solid`, hitstop (`set_mosaic`), chispas y sonido estéreo.
- **Jefe Gigante Horneado en Fondo (0 sprites de casco)**: en el Sector 2 (*Core Sanctum*), el **HYPERION COLOSSUS** reside en `sector2.json`; solo el reactor vulnerable (`BossCore`) consume un slot + halo `draw_sprite_ex`.
- **Sub-pools en arreglos `int[]` (0 slots de entidad)**: balas del jugador, proyectiles enemigos, chispas y brasas orbitales ambientales escalados por tier, manteniendo libres ~170–190 slots de `200` visibles en telemetría HUD (`F<free_slots>`).
- **Audio WAV PCM Estéreo + Panning + Reverb**: `.wav` nativo en las 8 consolas 64-bit, `set_audio_pan` dinámico según posición en cámara y `set_reverb(140)` en el túnel del jefe.
- **Post-procesado seguro**: `FX_SKY_GRADIENT` (Sector 1), `FX_RASTER_WAVE` leve + `BLEND_SUB` + visor táctico `set_window` (Sector 2), `BLEND_ADD` en daño y `set_mosaic` en hitstop.

---

## 4. Diseño del Juego

- **Sector 1 — Orbital Deck**: Plataforma de estación orbital sobre un planeta anillado. Celdas de energía destructibles (`tile 8`), *Walkers* patrulleros, *Interceptors* aéreos con movimiento senoidal (`sin()`), y núcleos *EnergyCell*.
- **Sector 2 — Core Sanctum**: Túnel blindado con atmósfera de reactor (`BLEND_SUB`, `FX_RASTER_WAVE`, `set_reverb(140)`, visor `set_window`) y el **HYPERION COLOSSUS** con su ojo/núcleo `BossCore` rodeado por un halo energético (`draw_sprite_ex`).
- **Controles**:
  - `LEFT` / `RIGHT`: mover y voltear sprite (arrastra parallax dual).
  - `A`: salto / confirmar en título, Game Over y Victoria.
  - `B`: disparo rápido de plasma doble (hacia sub-pool sin gastar slots).
  - `START`: iniciar / reiniciar partida.

---

## 5. Correcciones de Motor y Assets Realizadas Durante la Validación

1. **`tools/make_console_assets.py` (Bug real en Dreamcast)**: `'dreamcast'` faltaba en `_RGB565_MAP_PORTS`, por lo que los mapas pre-renderizados se empaquetaban en `RGBA5551` y se copiaban con `memcpy` directo al canvas `CONSOLE_RGB565` de Dreamcast (desplazando los canales verde y azul). Se añadió `'dreamcast'` a `_RGB565_MAP_PORTS`.
2. **`src/ports/native/plat_console.c` (Bug real en Dreamcast `script_map`)**: `script_tile_pixel()` omitía `MACONDO_TARGET_PORT == 7`, así que `map_set()` habría escrito `RGBA5551` en lugar de `RGB565`. Se agregó `MACONDO_TARGET_PORT == 7 ||` a la rama `RGB565`.
3. **`src/hal/hal_raylib.c` (Bug real de paridad en Desktop)**: `hal_draw_tilemap()` retornaba al dibujar un mapa Tiled (`draw_loaded_tiled_map`) sin llamar a `draw_background_bands(scroll_x)`, ocultando el parallax dual en escritorio. Se añadió la llamada tras `draw_loaded_tiled_map()` y se recompiló `macorun.exe`.
4. **Sprites `.bmp` → RGBA `.png`**: los `.bmp` de 24 bits mostraban cajas negras opacas al rotar en Raylib; se convirtieron los 14 sprites a PNG RGBA de 32 bits con transparencia real (`alpha = 0`).
5. **Cielo nocturno consistente (`tile 10`/`11` + tiras `320×96`)**: `plat_console.c` limpia los tilemaps con azul diurno `#58B0F8`, y había un hueco de 8 px entre `y=88` y `row 6` (`y=96`). Se extendieron `sky_far.png` y `sky_mid.png` a `320×96` y se rellenaron las filas `6..12` vacías con paneles oscuros no sólidos (`tile 10` en Sector 1, `tile 11` en Sector 2), reemplazando además los bloques `tile 8` destruidos por `10`/`11`.
6. **Hallazgo documentado (`maco_map_get` en mapas Tiled nativos)**: en escritorio `hal_map_get` consulta el mapa Tiled `.json` cargado (permitiendo destruir `tile 8`), mientras que en `src/ports/native/maco_core.c` `maco_map_get()` lee únicamente `maco_script_map_cells[]` (vacío hasta llamar `map_create()`).

---

## 6. Resultados de Pruebas Visuales y Gameplay (Desktop vs 3 Consolas al Azar)

Consolas seleccionadas al azar (semilla `'hyperion_core_64bit'`): **`dreamcast`**, **`ps2`**, **`xbox360`**.

| Plataforma | Tier | Badge título | HUD gameplay | Entidades libres | Resolución / Backend | Resultado visual/gameplay |
| --- | --- | --- | --- | --- | --- | --- |
| **Desktop (Windows)** | T4 | `DESKTOP MAX` | `S 550 H 5 L 1 T4 F 32749` | 32,749 / 32,767 | `320×240` Raylib GL | OK — parallax dual, rotación limpia sin cajas negras, disparo rápido, bloques destructibles y chispas. |
| **Dreamcast** | T1 | `DC PVR2 16HW` | `S 400 H 5 L 1 T1 F 190` | 190 / 200 (10 activas) | `640×480` Flycast (PVR2 bilinear) | OK — colores `RGB565` corregidos, rotación HW, parallax dual, disparo y puntuación real (`S 400`). |
| **PlayStation 2** | T2 | `PS2 GS QUAD` | `S 400 H 5 L 1 T2 F 188` | 188 / 200 (12 activas) | `640×512` PCEE2 (GS `BGR555`) | OK — ruta HW GS sin rotación (`angle=0`), parallax dual, oleada T2, disparo y puntuación real (`S 400`). |
| **Xbox 360** | T4 | `X360 XENON HD` | `S 0 H 5 L 1 T4 F 182` | 182 / 200 (18 activas) | `1920×1080` Xenia Edge (`3×` pillarbox) | OK — oleada máxima T4 (18 entidades + 7 balas + 7 brasas), parallax dual, `HC_USE_SAVE=0`. |

---

## 7. Exportación Final a Todas las Consolas 64-bit (8/8 OK)

| Port | Tier | Arrays | Bytecode P-code | Artefacto exportado | Tamaño |
| --- | --- | ---: | ---: | --- | ---: |
| `dreamcast` | T1 | `120 / 4096` | `1,625` inst | `build/exports_64bit_test/hyperion_dc.cdi` | `3,374,309 B` |
| `n64` | T1 | `120 / 4096` | `1,619` inst | `build/exports_64bit_all/hyperion_core_64bit_n64.z64` | `1,327,104 B` |
| `ps2` | T2 | `154 / 4096` | `1,678` inst | `build/exports_64bit_test/hyperion_ps2.iso` | `3,178,496 B` |
| `portmaster` | T3 | `206 / 4096` | `1,701` inst | `build/exports_64bit_all/hyperion_core_64bit_portmaster.zip` | `1,200,118 B` |
| `android` | T3 | `206 / 4096` | `1,701` inst | `build/exports_64bit_all/hyperion_core_64bit_android.apk` | `1,192,496 B` |
| `switch` | T4 | `258 / 4096` | `1,710` inst | `build/exports_64bit_all/hyperion_core_64bit_switch.nro` | `1,355,005 B` |
| `xbox360` | T4 | `258 / 4096` | `1,706` inst | `build/exports_64bit_test/hyperion_x360.xex` (+ `.iso`, `.mac`) | `585,728 B` (`.xex`) |
| `ps3` | T4 | `258 / 4096` | `1,710` inst | `build/exports_64bit_all/hyperion_core_64bit_ps3.self` | `144,288 B` (`+ASSETS/`) |

**Resultado**: `8/8` consolas 64-bit compiladas y exportadas correctamente desde el mismo script `examples/showcase/hyperion_core_64bit/main.maco` sin errores.
