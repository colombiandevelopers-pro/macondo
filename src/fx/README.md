# Macondo FX — Arquitectura C99 / ASM Multiplataforma (8/16/32/64 bits)

Este directorio contiene la implementación unificada en **C99 estricto + optimizaciones reales en ASM y chip** para motores pseudo-3D y 3D clásicos sobre Macondo, reutilizando un único núcleo matemático y de escena sin exponer cabeceras de SDK ni trucos de hardware al código de juego.

El documento técnico completo se encuentra en [documentation/motores retro.txt](../../documentation/motores%20retro.txt).

## Niveles de capacidad (`fx_config.h`)

| Nivel | Bits | Presupuesto FB | Entidades | Buckets Z | Destinos principales |
|-------|------|----------------|-----------|-----------|----------------------|
| `FX_TIER_0_64BIT` | 64 | 320×240 | 128 | 64 | x86_64, Switch (AArch64), N64, PS2, PS3 |
| `FX_TIER_1_32BIT` | 32 | 240×160 | 64 | 32 | GBA, NDS, 3DS, Vita, GP32, Saturn, 32X, Dreamcast, PS1, PSP, GameCube, Wii, DOS, VB, PC-FX, WASM |
| `FX_TIER_2_16BIT_FAST` | 16 | 128×112 | 64 | 32 | Mega Drive/Genesis, Sega CD, Neo Geo, Amiga, CD32, Atari ST, X68000, PC Engine |
| `FX_TIER_3_16BIT_HW` | 16 | 112×96 | 48 | 32 | SNES (HDMA/Modo 7 + Super FX 2 opcional), WonderSwan Color, PC-98, TI-99/4A |
| `FX_TIER_4_8BIT` | 8 | 0×0 (tiles/sprites) | 24 | 16 | NES, C64, VIC-20, Apple II, Atari 8b, BBC, SMS, Game Gear, GB/GBC, MSX, ZX, CPC, Pokémon Mini |

Define `FX_NO_ARCH_ASM` para forzar el fallback portátil C99 puro en cualquier destino.

## Mapa de archivos

### Núcleo común y utilidades
- `fx_config.h` — Detección de tier (0..4), qualifiers (`FX_IWRAM_CODE`, `FX_ALIGN4`, `FX_ALIGN8`, `FX_FASTCALL`), `FX_HAS_INT64` y bitmask `FX_CAP_*` (incluyendo `FX_CAP_64BIT`, `FX_CAP_FPU`, `FX_CAP_SIMD`, `FX_CAP_HW_POLY`, `FX_CAP_CHUNK2TILE`, `FX_CAP_LINE_SCROLL`, `FX_CAP_SPRITE_SCALE`).
- `fx_math.h` / `fx_math.c` — Punto fijo `fx16_t` (Q8.8) y `fx32_t` (Q16.16) con ruta exacta `int64_t` en CPUs de 64 bits, LUTs `fx_sin_lut` / `fx_inv_z_lut` en ROM y ganchos `FX_HAS_ASM_*`.
- `fx_scene.h` — `FxEntity3D`, `FxCamera3D`, `fx_scene_add()`, colisión AABB 3D, proyección en perspectiva/isométrica y ordenamiento Z por buckets O(n) sin `qsort()`.
- `fx_hal.h` / `fx_hal_stub.c` — Contrato HAL de efectos y implementación C99 de referencia.
- `fx_all.h` — Cabecera conveniente que incluye todos los motores.
- `fx_port_matrix.h` — Matriz declarativa `MACONDO_FX_PORT_LIST` con todos los ports soportados.
- `tests/fx_test.c` — Suite portátil de pruebas unitarias para matemáticas, escena, HAL y los 6 motores.
- `tests/fx_bench.c` — Benchmark de rendimiento (matemáticas, triángulos planos, raycasting, Modo 7 DDA y vóxeles).

### ISRs de scanline reales (`arch/`)
- `fx_nes_mmc3_irq.s` — Handler IRQ MMC3 para bandas de H-scroll (`$2005`) desde `g_nes_fx_scroll_lo`.
- `fx_gb_stat_isr.s` — ISR `STAT LYC` para Game Boy / GBC (`rSCX` `$FF43`) desde `g_z80_fx_scroll_x`.
- `fx_sms_line_isr.s` — ISR VDP Line Interrupt para Master System / Game Gear (reg 8 vía puerto `$BF`).

### Motores (`engines/`)
- `fx_scanline_scaler.h` — Híbrido OutRun, 3-D WorldRunner, Space Harrier, Sky Destroyer.
- `fx_iso.h` — Isométrico / perspectiva caballera sin divisiones.
- `fx_affine.h` — Modo 7 / plano afín.
- `fx_raycast.h` — Raycasting / portales 2.5D estilo Wolf3D / Doom.
- `fx_poly.h` — Polígonos planos / wireframe con culling 2D.
- `fx_voxel.h` — Terreno por vóxeles / heightmap estilo Comanche con Y-buffer.

### Backends HAL (`hal/`)
- `fx_fb_common.h` — Primitivas compartidas optimizadas: clear 64/32-bit, hline alineado a 32 bits, triángulos planos sin división por scanline (Q16.16 edge stepping), suelo afín DDA por scanline y vline texturizado con wrap potencia de 2.
- `fx_hal_desktop.c` — Escritorio x86_64/32 (Raylib opcional vía `-DMACONDO_RAYLIB_FX`).
- `fx_hal_arm_modern.c` — Switch (AArch64), NDS, 3DS, Vita, GP32, N-Gage, Playdate, GW_STM32, 3DO.
- `fx_hal_gba.c` — GBA (ARM7TDMI IWRAM, Modo 2 afín, Modo 4 + DMA3).
- `fx_hal_saturn.c` — Sega Saturn (Dual SH-2 + VDP2 doble búfer).
- `fx_hal_32x.c` — Sega 32X (Dual SH-2 + framebuffer lineal 8bpp MARS `0x24000000`).
- `fx_hal_dreamcast.c` — Sega Dreamcast (SH-4 + FPU + PowerVR2).
- `fx_hal_ps1.c` — PlayStation 1 (R3000A + GTE) y PSP (Allegrex + VFPU).
- `fx_hal_n64.c` — Nintendo 64 (VR4300) y PlayStation 2 (R5900 EE).
- `fx_hal_ppc.c` — GameCube, Wii, Pippin (PPC32) y PlayStation 3 (Cell PPU PPC64).
- `fx_hal_dos.c` — MS-DOS (DJGPP Mode 13h `0xA0000`), FM Towns, WonderSwan/Color, PC-98.
- `fx_hal_md.c` — Mega Drive/Genesis, Sega CD, Neo Geo, Amiga, CD32, Atari ST, X68000 (H-scroll + SAT + Chunky-to-Tile 4bpp ASM).
- `fx_hal_pce.c` — PC Engine / TurboGrafx-16 (HuC6280 RCR + SAT).
- `fx_hal_snes.c` — SNES (HDMA `BG1HOFS` / Modo 7 `M7A..M7D` + Super FX 2 opcional vía `MACO_SNES_SUPERFX=1`).
- `fx_hal_nes.c` — Familia 6502/65C02 (NES MMC3 IRQ + OAM LOD, C64, VIC-20, Apple II, Atari 8b, BBC).
- `fx_hal_8bit_z80.c` — Familia Z80/SM83 (SMS, Game Gear, GB/GBC, MSX, ZX, CPC, ColecoVision, Pokémon Mini).

### Optimizaciones por CPU y ASM (`arch/`)
| Bits | Cabecera | ASM | Instrucciones / Técnica |
|------|----------|-----|-------------------------|
| 64 | `fx_x86_64.h` | inline C99 | `int64_t` nativo exacto Q16.16, SSE2/AVX2 baseline |
| 64 | `fx_arm64.h` | `fx_arm64_math.s` | `smull` + `asr #16`, `ldrh` LUT `fx_project_z_asm` |
| 64 | `fx_mips64.h` | `fx_mips64_math.s` | `mult` + `mflo`/`mfhi` compatible VR4300 y PS2 R5900 |
| 64 | `fx_ppc64.h` | `fx_ppc64_math.s` | `mulld` + `sradi` (ELF v1 `.opd` para PS3 PSL1GHT) |
| 32 | `fx_arm7.h` | `fx_arm_math.S` | ARMv4T `.iwram`/`.itcm`, `smull`, hline burst 32-bit |
| 32 | `fx_sh2.h` | `fx_sh2_math.s` | `muls.w`, `dmuls.l`+`xtrct`, `project_z`, hline burst 32-bit |
| 32 | `fx_sh4.h` | `fx_sh4_math.s` | SH-4 little-endian `muls.w`, `dmuls.l`+`xtrct`, hline burst |
| 32 | `fx_mips32.h` | `fx_mips32_math.s` | `mult` + `mflo`/`mfhi`, `project_z`, hline burst 32-bit |
| 32 | `fx_ppc32.h` | `fx_ppc32_math.s` | `mullw`, `mulhw`+`rlwimi` |
| 32 | `fx_x86_32.h` | `fx_x86_32_math.s` | `imul` + `shrd` (DJGPP COFF) |
| 32 | `fx_v810.h` | inline C99 | HW `MUL` en V810 (VB / PC-FX) |
| 32 | `fx_wasm.h` | inline C99 | Memoria lineal + `i64` WASM |
| 16 | `fx_68k.h` | `fx_68k_math.s` | `muls.w`, Q16.16 sin `__mulsi3`, `project_z`, hline `move.l`, Chunky-to-Tile 4bpp |
| 16 | `fx_65c816.h` | `fx_65c816_math.asm` | Multiplicador HW S-CPU `$4202/$4203` (WLA-DX) |
| 16 | `fx_ia16.h` | `fx_ia16_math.s` | `imulw` 16×16→32 (WonderSwan / PC-98) |
| 16 | `fx_tms9900.h` | inline C99 | HW `MPY` + TMS9918A (TI-99/4A) |
| 8 | `fx_6502.h` | `fx_6502_math.s` | Shift-add 16×16 en zero-page + LUT `project_z` (ca65) |
| 8 | `fx_z80.h` | `fx_z80_math.s` / `fx_sm83_math.s` | `sdcccall(1)` Z80 y SM83 separados |
| 8 | `fx_s1c88.h` | inline C99 | Pokémon Mini (HW `MLT`, LCD 96×64 1bpp) |

## Integración opcional en HALs existentes

Define `-DMACONDO_FX_ENABLE` al compilar [hal_snes.c](../hal/hal_snes.c), [hal_genesis.c](../hal/hal_genesis.c) o [hal_gba.c](../hal/hal_gba.c) para activar `fx_hal_init()`, `fx_hal_begin_frame()` y `fx_hal_end_frame()` con cero sobrecosto cuando está desactivado.

## Verificación

- **47+ objetivos compilados/ensamblados y verificados (0 fallos de `src/fx/`)** con los toolchains reales de `.toolchain/`: MinGW x86_64 (+ Raylib 5.5), devkitA64 (Switch), N64 MIPS64, PS2 R5900, PS3 PPC64, devkitARM (GBA + `MACONDO_FX_ENABLE`), PS Vita (Cortex-A9), Yaul SH-2 (Saturn/32X), SH-4 (Dreamcast), PSn00bSDK (PS1), PSP (Allegrex), devkitPPC (GameCube/Wii), DJGPP (MS-DOS), IA-16 (WonderSwan/PC-98), TMS9900 (TI-99/4A), llvm-v810 (VB/PC-FX), SGDK (68000), PVSnesLib (`65c816` + `MACONDO_FX_ENABLE` + `MACO_SNES_SUPERFX=1`), `cc65-snapshot` (6502/HuC6280 + `fx_nes_mmc3_irq.s`), GBDK (SM83 + `fx_gb_stat_isr.s`) y SDCC (Z80 + `fx_sms_line_isr.s`).
- **Resolución de símbolos `nm`**: 100% de imports `fx_*` entre HAL y ASM verificados.
- **Benchmark escritorio x86_64 (320×240, `-O2`)** (`tests/fx_bench.c`):
  - `fx_mul88+sin`: ~2000 Mops/s · `fx_mul1616`: ~2000 Mops/s
  - `flat_triangle`: ~1,000,000 tris/s · `raycast_frame`: ~40,000 FPS
  - `affine_mode7`: ~100,000 FPS · `voxel_terrain`: ~33,333 FPS
- **Ejecución real en emulador MS-DOS (DOSBox-Staging + DJGPP + `fx_x86_32_math.s`)**:
  - `fx_test.c`: **PASS** (`tier=1, fb=240x160, caps=0x0071`).
  - `fx_bench.c`: `fx_mul88+sin` 6.1 Mops/s · `fx_mul1616` 18.2 Mops/s · `flat_triangle` 18,200 tris/s · `raycast_frame` 3,640 FPS · `affine_mode7` 3,640 FPS · `voxel_terrain` 1,820 FPS.
- **Enlazado real de ROM GBA (`devkitARM` `gba.specs`)**:
  - `fx_test.gba` enlazada sin errores ni warnings (con framebuffer en EWRAM `0x02000000`, `mul` ARMv4-seguro `Rd != Rm` y rutinas ASM en `.iwram` `0x0300xxxx` automáticamente gracias a la extensión `.S`).
- **Genesis/Mega Drive (`src/hal/hal_genesis.c`)**: compilación limpia (`exit=0`) bajo SGDK 2.x con `-DMACONDO_FX_ENABLE`.
