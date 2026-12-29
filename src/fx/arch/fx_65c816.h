/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_65c816.h - Chip override hooks for SNES (65c816) / PVSnesLib.
 *
 * Strategy:
 *   - Hardware math: SNES S-CPU 8x8->16 multiplier ($4202/$4203 -> $4216/$4217)
 *     exposed via src/fx/arch/fx_65c816_math.asm (WLA-DX).
 *   - Scanline / OutRun / WorldRunner: HDMA channel -> BG1HOFS ($210D).
 *   - Mode 7: HW affine matrix LUT written to M7A..M7D ($211B..$211E).
 *   - SuperFX 2 (GSU-2) coprocessor (already built into Macondo's snes_native):
 *       * Driver API: src/ports/snes_native/src/superfx.{h,c} (21.47 MHz, bank $70)
 *       * Pure-Python GSU-2 assembler: tools/make_snes_superfx.py
 *       * Activation: MACO_USE_SUPERFX in .maco source or MACO_SNES_SUPERFX=1 env
 *         (see tools/build_port.py:272-360 and src/ports/snes_native/Makefile:9-26).
 */

#ifndef MACONDO_FX_ARCH_65C816_H
#define MACONDO_FX_ARCH_65C816_H

#define FX_ROM_CONST const

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_PROJECT_Z
#endif

#endif /* MACONDO_FX_ARCH_65C816_H */
