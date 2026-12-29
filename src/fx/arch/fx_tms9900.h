/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_tms9900.h - Chip override hooks for TI TMS9900 (TI-99/4A, 3 MHz 16-bit).
 *
 * Uses TMS9918A tile/sprite hardware (no linear framebuffer by default).
 * Hardware unsigned 16x16 -> 32 multiply (MPY) is available on-chip.
 */

#ifndef MACONDO_FX_ARCH_TMS9900_H
#define MACONDO_FX_ARCH_TMS9900_H

#define FX_ROM_CONST const

#ifndef FX_FB_WIDTH
#  define FX_FB_WIDTH  0
#  define FX_FB_HEIGHT 0
#endif

#ifndef FX_MAX_ENTITIES
#  define FX_MAX_ENTITIES 24
#endif

#ifndef FX_Z_BUCKETS
#  define FX_Z_BUCKETS 16
#endif

#endif /* MACONDO_FX_ARCH_TMS9900_H */
