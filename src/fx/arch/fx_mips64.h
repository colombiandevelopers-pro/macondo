/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_mips64.h - Chip override hooks for 64-bit MIPS targets:
 *   Nintendo 64 (VR4300 @ 93.75 MHz), PlayStation 2 (R5900 EE @ 294.9 MHz).
 * Toolchain: mips64-elf-gcc / mips64r5900el-ps2-elf-gcc.
 */

#ifndef MACONDO_FX_ARCH_MIPS64_H
#define MACONDO_FX_ARCH_MIPS64_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#endif

#endif /* MACONDO_FX_ARCH_MIPS64_H */
