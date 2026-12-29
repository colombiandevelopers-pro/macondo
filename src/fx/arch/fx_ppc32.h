/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_ppc32.h - Chip override hooks for 32-bit PowerPC targets:
 *   GameCube (Gekko @ 486 MHz), Wii (Broadway @ 729 MHz), Pippin (PPC 603).
 * Toolchain: devkitPPC powerpc-eabi-gcc.
 */

#ifndef MACONDO_FX_ARCH_PPC32_H
#define MACONDO_FX_ARCH_PPC32_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#endif

#endif /* MACONDO_FX_ARCH_PPC32_H */
