/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_x86_32.h - Chip override hooks for 32-bit x86 targets:
 *   MS-DOS (DJGPP 386/486/Pentium Mode 13h/VESA), FM Towns, Xbox (PIII).
 */

#ifndef MACONDO_FX_ARCH_X86_32_H
#define MACONDO_FX_ARCH_X86_32_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#endif

#endif /* MACONDO_FX_ARCH_X86_32_H */
