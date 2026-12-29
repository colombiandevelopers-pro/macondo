/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_mips32.h - Chip override hooks for 32-bit MIPS targets:
 *   PlayStation 1 (R3000A @ 33.86 MHz + GTE), PSP (Allegrex @ 333 MHz + VFPU).
 * Toolchain: psn00bsdk mipsel-none-elf-gcc / pspdev psp-gcc.
 */

#ifndef MACONDO_FX_ARCH_MIPS32_H
#define MACONDO_FX_ARCH_MIPS32_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#  define FX_HAS_ASM_HLINE
#endif

#endif /* MACONDO_FX_ARCH_MIPS32_H */
