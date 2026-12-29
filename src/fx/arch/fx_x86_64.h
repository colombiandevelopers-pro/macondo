/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_x86_64.h - Desktop 64-bit (MinGW-w64 / Linux / macOS) hook header.
 *
 * On x86_64, native 64-bit integer math gives exact Q16.16 products with zero
 * shift-split precision loss, and SSE2/AVX2 are always available (baseline).
 */

#ifndef MACONDO_FX_ARCH_X86_64_H
#define MACONDO_FX_ARCH_X86_64_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_HAS_INT64
#  define FX_HAS_INT64 1
#endif

#endif /* MACONDO_FX_ARCH_X86_64_H */
