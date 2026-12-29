/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_ppc64.h - Chip override hooks for 64-bit PowerPC targets:
 *   PlayStation 3 (Cell PPU @ 3.2 GHz).
 * Toolchain: powerpc64-ps3-elf-gcc.
 */

#ifndef MACONDO_FX_ARCH_PPC64_H
#define MACONDO_FX_ARCH_PPC64_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#endif

#endif /* MACONDO_FX_ARCH_PPC64_H */
