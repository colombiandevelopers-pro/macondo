/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_sh4.h - Chip override hooks for Hitachi SH-4 (Sega Dreamcast @ 200 MHz).
 * Toolchain: sh-elf-gcc (little-endian SH-4, leading underscore ABI).
 */

#ifndef MACONDO_FX_ARCH_SH4_H
#define MACONDO_FX_ARCH_SH4_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#  define FX_HAS_ASM_HLINE
#endif

#endif /* MACONDO_FX_ARCH_SH4_H */
