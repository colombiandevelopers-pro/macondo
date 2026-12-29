/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_sh2.h - Chip override hooks for Hitachi SH-2 (Sega Saturn / Sega 32X).
 * Toolchain: sh2eb-elf-gcc (Yaul / big-endian SH-2).
 *
 * Enables real SH-2 hardware multiply instructions (muls.w, dmuls.l + xtrct),
 * LUT perspective projection, and 32-bit word-aligned horizontal span fill
 * via src/fx/arch/fx_sh2_math.s.
 */

#ifndef MACONDO_FX_ARCH_SH2_H
#define MACONDO_FX_ARCH_SH2_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#  define FX_HAS_ASM_HLINE
#endif

#endif /* MACONDO_FX_ARCH_SH2_H */
