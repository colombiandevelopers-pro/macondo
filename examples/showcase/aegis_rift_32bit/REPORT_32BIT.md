# Reporte de Arquitectura 32-bit en Macondo y Diseño de `AEGIS RIFT 32-BIT`

Fecha: 2026-12-31  
Objetivo: Auditar los **28 ports clasificados como 32-bit** en `src/compiler/platform_preprocessor.h`, documentar cómo explotar al máximo el hardware real y las capacidades del runtime nativo AOT de cada consola (desde los extremos más limitados hasta los de mayor presupuesto), y diseñar el showcase adaptativo de código único **`examples/showcase/aegis_rift_32bit/`**.

---

## 1. Inventario Completo de Ports 32-bit (28/99 destinos)

Fuente: `src/compiler/platform_preprocessor.h` (`platform_bits[] == 32`), `tools/target_profiles.py`, `tools/build_port.py` y los builders `build_console_ports.py`, `build_devkit_ports.py`, `build_next_ports.py`, `build_phase1..5_ports.py`, `build_level1/4/5_ports.py`, `build_native_platforms.py` y `build_sega32x_sh2.py`.

| # | Port | Pantalla lógica (`CAM_Y`) | Entidades | Celdas array | Audio | Pipeline / Backend real | Restricciones clave / hallazgos de código |
| ---: | --- | --- | ---: | ---: | --- | --- | --- |
| 75 | `pockstat` | **32×32** (1-bit LCD) | 8 | 64 | `.m8t` DAC IRQ | `plat_pockstat.c` (ARM7TDMI @ 4 MHz) | **1,280 B RAM útil** (`0x600-0x100`). Sin lectura 8-bit de flash (`LDRB` falla). Sin `MACO_HAS_HW_*`, sin strings, sin BG, fade Bayer 4×4. |
| 3 | `gba` | **240×160** (`80`) | 32 | 4096 | `.m8t` PSG | `plat_gba.c` (libtonc, ARM7TDMI) | **HW real**: `OBJ_AFFINE` (32 matrices), HBlank ISR (`FX_SPLIT_SCROLL`, `FX_RASTER_WAVE`), `REG_BLDCNT`, `REG_MOSAIC`, `REG_WIN0` cutout real, `REG_SOUNDCNT_L` pan, SRAM save, `script_map` (w≤192). Sin `draw_background`, `start_scroll`, ni reverb. |
| 10 | `jaguar` | 320×240 (`0`) | 32 | 4096 | `.m8t` JERRY SSI | `plat_jaguar.c` + `jaguar/backend.c` | Bloques de mapa **RLE cacheados** (`24` bloques en RAM) + blitter hardware. Preprocesador omite `HDMA`/`SPRITE_EX`/`BLEND`/`MOSAIC`/`WINDOW`/`BACKGROUND`/`SCROLL`/`SAVE`/`SCRIPT_MAP`. |
| 72 | `sega32x` | 320×224 (`16`) | 32 | 1024 | `.m8t` PSG | Dual: SGDK (MD) o Dual SH-2 (`mars_backend.c`) | **Hallazgo crítico**: sin assets Mode 7 usa SGDK Mega Drive con cabecera MARS; con Mode 7 cambia a SH-2 dual 8bpp (`plat_solid()` stub en ese modo). Sin `script_map`, sin `mosaic`, sin `reverb`. |
| 64 | `ngage` | **176×208** (`16`, vertical!) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `ngage/backend.c` | Único 32-bit en **formato retrato**. `script_map = 0`. Requiere HUD compacto de 22 columnas. |
| 66 | `vb` | 320×224 (`16`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `vb/backend.c` | LCD estereoscópico **2bpp rojo/negro** (V810). `draw_sprite_ex` cae a `plat_draw_sprite`. Sin `mosaic`/`blend` útiles. `script_map = 0`. |
| 67 | `playdate` | 320×240 (`0`) | 64 | 1024 | `.wav` PCM | `plat_console.c` + `playdate/backend.c` | LCD **1-bit** (400×240 físico). Builder **no define `MACO_HAS_HW_*`**. `draw_sprite_ex` cae a sprite normal. `script_map = 0`. |
| 62 | `amiga` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `amiga/backend.c` | **512 KiB Chip RAM** (auto-spill a ADF si >440 KiB). `draw_sprite_ex` cae a sprite normal. `script_map = 0`. |
| 57 | `fmtowns` | 320×240 (`0`) | 32 | **512** | `.wav` PCM | `plat_console.c` + `fmtowns/backend.c` | Presupuesto de arrays reducido a **512 celdas** (386DX). ISO9660. `script_map = 0`. |
| 48 | `pcfx` | **256×240** (`0`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `pcfx/backend.c` | Pantalla estrecha 256×240. `draw_sprite_ex` cae a sprite normal. `script_map = 0`. |
| 49 | `3do` | 320×240 (`0`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `3do/backend.c` | ARM60, ISO, reverb real en preprocesador. `script_map = 0`. |
| 68 | `gw_stm32` | 320×240 (`0`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `gw_stm32/backend.c` | Cortex-M7 STM32H7 RGB565. `script_map = 0`. |
| 91 | `cd32` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `plat_console.c` (Amiga AGA) | 68EC020, 2 MiB Chip RAM, ISO bootable. `script_map = 0`. |
| 92 | `archimedes` | 320×200 (`40`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `archimedes/` | ARM2/ARM3 RISC OS, auto-spill si excede slot RAM. `script_map = 0`. |
| 93 | `gp32` | 320×240 (`0`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `gp32/` | ARM9 133 MHz, `.fxe`, RGBA5551. `script_map = 0`. |
| 98 | `pippin` | 320×240 (`0`) | 32 | 1024 | `.wav` PCM | `plat_console.c` + `pippin/` | PowerPC 603, perfil GP32. `script_map = 0`. |
| 8 | `saturn` | 320×240 (`0`) | 32 | 4096 | `.wav` PCM | `plat_console.c` + `saturn/backend.c` | `background` + `scroll` + `script_map` + `reverb` + `audio_pan`. Sin `mosaic` ni `window` en preprocesador. |
| 6 | `ps1` | 320×240 (`0`) | **80** | 4096 | `.wav` PCM | `plat_ps1.c` + HAL PSn00bSDK | **80 entidades**, `background`, `script_map`, `blend`, `hdma`, `reverb`, `audio_pan`. Sin `start_scroll`, `mosaic` ni `window` en preprocesador. |
| 36 | `msdos` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + DJGPP | x86 protegido 32-bit, capacidades completas. |
| 38 | `wasm` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + Emscripten | WebAssembly `.html` single-file, capacidades completas. |
| 39 | `gamecube` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + GX (`1024×256` padded) | PPC Gekko, AESND 48 kHz, Memory Card MCS3. |
| 40 | `wii` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + GX | PPC Broadway, AESND 48 kHz, SD libfat. |
| 41 | `nds` | 320×240 (`0` → HW 256×192) | **100** | 4096 | `.wav` PCM | `plat_console.c` + DMA Mode 5 BG3 | Escalado afín HW 4:5 (`0x140`), fuente compensada en `text.c`, VCOUNT pacing 60 Hz. |
| 42 | `3ds` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + NDSP 48 kHz | ARM11, `.3dsx` centrado en 400×240 BGR8. |
| 45 | `psp` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + GE + MPAR | MIPS Allegrex, `.pbp` con `DATA.PSAR`. |
| 46 | `xbox` | 320×240 (`0`) | **100** | 4096 | `.wav` PCM | `plat_console.c` + nxdk | Pentium III, `.xbe` + disc companion. |
| 52 | `loopy` | **256×224** (`16`) | **200** | 4096 | `.wav` PCM | `plat_console.c` + SH-1/SH-2 | Paridad de capacidades con Vita (`200` ent, `script_map=1`), pero pantalla `256×224`. |
| 65 | `vita` | 320×240 (`0`) | **200** | 4096 | `.wav` PCM | `plat_console.c` + VitaSDK | ARM Cortex-A9, `.vpk`, **máximo tier 32-bit** (incluye raycaster `hdma=5/6/7`). |

---

## 2. Hallazgos Críticos (Divergencias Preprocesador vs Runtime)

Al auditar `src/compiler/platform_preprocessor.h` frente a los builders reales se detectaron 4 divergencias que un script portable debe manejar explícitamente:

1. **`MACONDO_HAS_SCRIPT_MAPS` sobre-reporta soporte**: `platform_preprocessor.h` activa `MACONDO_HAS_SCRIPT_MAPS = 1` para todo `port >= 36` (excepto 77–83), pero en los builders `MACO_SCRIPT_MAP` vale `0` en `ngage`, `vb`, `playdate`, `gw_stm32`, `amiga`, `cd32`, `archimedes`, `gp32`, `pippin`, `pcfx`, `3do`, `fmtowns` y `sega32x`. Solo `desktop`, `gba`, `ps1`, `saturn`, `msdos`, `wasm`, `gamecube`, `wii`, `nds`, `3ds`, `psp`, `xbox`, `loopy` y `vita` lo implementan.
2. **`MACONDO_HAS_*` en `playdate`, `vb` y `pockstat`**:
   - `playdate` no define `MACO_HAS_HW_*` en `build_phase2_ports.py`.
   - `vb` es 2bpp rojo/negro y `playdate` es 1-bit: efectos `blend`/`mosaic`/`window` oscuros degradan legibilidad.
   - `pockstat` recibe `MACONDO_HAS_SCROLL=1` / `SCRIPT_MAPS=1` / `SAVE=1` aunque solo tiene 1,280 B de RAM y pantalla 32×32.
3. **`jaguar` sub-reporta en el preprocesador**: `build_native_platforms.py` activa `MACO_HAS_HW_*` para Jaguar, pero `platform_preprocessor.h` lo trata como `LOW_RESOURCE` sin `HDMA`/`BLEND`/`WINDOW`/`BACKGROUND`.
4. **`sega32x` tiene doble runtime**: sin assets Mode 7 compila con SGDK (tilemap real + scroll + PSG); con assets Mode 7 compila con el backend Dual SH-2 (`mars_backend.c`) donde `plat_solid()` retorna `0`. Para un juego de plataformas/acción con tilemap, evitar assets Mode 7 en 32X mantiene física y colisión sólidas.

---

## 3. Estrategia para Explotar el Hardware al Límite con un Solo Script

### Principios de eficiencia de fondos, scroll y sprites
1. **Fondos y Parallax en capas adaptativas (`AR_PARALLAX_*`)**:
   - **T3/T4 (con `MACONDO_HAS_BACKGROUND`)**: doble capa `draw_background(SPR_SKY_FAR, 2)` (nebulosa/lunas gemelas lejanas) + `draw_background(SPR_SKY_MID, 1)` (torres y pilares dimensionales). Donde `MACONDO_HAS_SCROLL` está activo (excl. `ps1`), además deriva el horizonte continuamente.
   - **T1 GBA (`MACONDO_HAS_HDMA_EFFECTS`)**: sin gastar VRAM en bitmaps parallax, usa **HBlank ISR real** (`set_hdma_effect(FX_SPLIT_SCROLL, ...)` en Sector 1 y `FX_RASTER_WAVE` en Sector 2) — coste casi nulo en CPU.
   - **T0 PocketStation**: scroll horizontal exacto al píxel mediante desplazamiento de palabras `uint32_t` en `LCD_VRAM`.
2. **Sub-pools en arreglos globales (0 slots de entidad)**:
   - Balas del jugador (`pb_*`), balas enemigas (`eb_*`), chispas (`sp_*`) y partículas ambientales (`em_*` en T3/T4) viven en arreglos `int[]` y se dibujan con `draw_sprite_world()`, liberando **100% de los slots de entidad** para enemigos, pickups y jefes.
   - Presupuesto escalado por tier:
     - `pockstat`: 0 arrays (1 disparo escalar, RAM ≤ 1,280 B)
     - `fmtowns` (`512` celdas): 6 PB / 4 EB / 4 chispas / 0 partículas (≤ 60 celdas)
     - `low`/`mid`: 8 PB / 6 EB / 6 chispas / 4 partículas
     - `high` (80–200 ent): 16 PB / 12 EB / 14 chispas / 8 partículas
3. **Sprites avanzados con `draw_sprite_ex` solo donde el runtime los aprovecha**:
   - Rotación/escala en el núcleo del jefe (T1 GBA vía `OBJ_AFFINE` hardware; T3/T4 vía rasterizador/GPU), pulso en cristales/balas y estela/afterimage en `Player`.
   - En consolas donde `draw_sprite_ex` cae a `plat_draw_sprite` (`amiga`, `vb`, `pcfx`, `playdate`), el macro `AR_USE_SPRITE_EX` desactiva las llamadas extra para no desperdiciar CPU.
4. **Jefe gigante pintado en tiles del fondo (0 sprites de casco)**:
   - En el Sector 2 (*Rift Core*), el titán mecánico completo vive en `sector2.json`; únicamente el núcleo vulnerable (`BossEye`) usa un slot de entidad + sprite animado/rotado.
5. **Terreno destructible donde `MACO_SCRIPT_MAP == 1`**:
   - Los bloques de energía de la grieta (`tile_id == 8`) se destruyen en tiempo real con `map_get` / `map_set` / `map_set_solid` + chispas + puntaje + audio estéreo.
6. **Post-procesado y audio posicional por capacidad**:
   - `set_blend(BLEND_SUB/ADD)` para tormenta de grieta y flash de daño (omitido en 1-bit/2bpp).
   - `set_mosaic(2..4)` para *hitstop* de impacto (solo GBA y T3/T4 con `MACONDO_HAS_MOSAIC`).
   - `set_window` como visor/linterna táctica en Sector 2 (solo `gba` y T3/T4 con `MACONDO_HAS_WINDOW`, ya que en GBA `REG_WINOUT=0` produce recorte real).
   - `set_audio_pan` estéreo según posición relativa a la cámara (`-100..100`).
   - `set_reverb` en el túnel del jefe (Sector 2) donde `MACONDO_HAS_REVERB == 1`.
   - `save_var` / `restore_var` del récord `high_score` en todos los destinos con `MACONDO_HAS_SAVE`.
7. **HUD responsivo (`MACO_UI_*`)**:
   - Adapta textos y anclajes automáticamente a `32×32` (`pockstat`), `176×208` retrato (`ngage`), `240×160` (`gba`), `256×224/240` (`loopy`/`pcfx`), `320×200` (`amiga`/`cd32`/`archimedes`), `320×224` (`sega32x`/`vb`) y `320×240` (resto).

---

## 4. Diseño de Juego: **AEGIS RIFT 32-BIT**

- **Concepto**: Acción-shooter lateral en un cañón dimensional dividido en **2 sectores**:
  1. **Sector 1 — Rift Canyon**: Cielo nebuloso con doble parallax, torres lejanas, bloques de energía destructibles (`tile 8`), *Rovers* patrulleros, *Rift Drones* con trayectoria senoidal (`sin()`), y *Rift Shards* dorados.
  2. **Sector 2 — Core Sanctum**: Túnel blindado con atmósfera de tormenta (`set_blend`), visor focalizado (`set_window`), eco de caverna (`set_reverb`), onda raster (`FX_RASTER_WAVE`) y el **Coloso Aegis** incrustado en el fondo con su ojo-núcleo (`BossEye`) que dispara ráfagas.
- **Densidad escalable por `MACONDO_MAX_ENTITIES`**:
  - Tier 0 (`pockstat`): 1 Rover + 1 Shard + disparo escalar.
  - Tier 1/2 (`gba`, `jaguar`, `sega32x`, `amiga`, `fmtowns`, etc.): 2 Rovers + 1 Drone + 2 Shards.
  - Tier 3 (`saturn`, `3do`, `cd32`, `gp32`, etc.): 3 Rovers + 2 Drones + 3 Shards.
  - Tier 4 (`ps1` 80, `msdos`/`wasm`/`gc`/`wii`/`nds`/`3ds`/`psp`/`xbox` 100, `loopy`/`vita` 200): **oleada extendida** (5 Rovers + 4 Drones + 4 Shards en S1, escalando aún más en `200` ent) + telemetría `free_entities()` en pantalla.
- **Controles**:
  - `LEFT`/`RIGHT`: mover + voltear sprite + parallax.
  - `A`: salto / confirmar en título y Game Over.
  - `B`: fuego de plasma rápido (hacia el sub-pool sin gastar slots).
  - `START`: iniciar / reiniciar partida.
