/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_v810.h - Chip override hooks for NEC V810 (32-bit RISC @ 20/21.47 MHz):
 *   Nintendo Virtual Boy, NEC PC-FX.
 * Toolchain: llvm-v810 (clang --target=v810).
 *
 * V810 has a single-cycle 32x32->64 hardware MUL instruction; pure C99
 * compiles directly to optimal RISC instructions with no libcalls needed.
 */

#ifndef MACONDO_FX_ARCH_V810_H
#define MACONDO_FX_ARCH_V810_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#endif /* MACONDO_FX_ARCH_V810_H */
