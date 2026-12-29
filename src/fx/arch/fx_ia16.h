/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_ia16.h - Chip override hooks for 16-bit x86 / NEC V30MZ targets
 * (WonderSwan / Color @ 3.07 MHz, PC-98 16-bit DOS).
 * Toolchain: ia16-elf-gcc.
 */

#ifndef MACONDO_FX_ARCH_IA16_H
#define MACONDO_FX_ARCH_IA16_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#endif

#endif /* MACONDO_FX_ARCH_IA16_H */
