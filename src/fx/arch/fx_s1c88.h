/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_s1c88.h - Chip override hooks for Epson S1C88 (Pokemon Mini, 4 MHz 8-bit).
 *
 * The S1C88 includes a hardware 8x8 -> 16-bit unsigned multiply instruction (MLT)
 * and a tiny 96x64 1bpp LCD (768 bytes VRAM), making wireframe and Super Scaler
 * sprite LOD viable while keeping framebuffer disabled by default.
 */

#ifndef MACONDO_FX_ARCH_S1C88_H
#define MACONDO_FX_ARCH_S1C88_H

#define FX_ROM_CONST const

#ifndef FX_FB_WIDTH
#  define FX_FB_WIDTH  0
#  define FX_FB_HEIGHT 0
#endif

#ifndef FX_MAX_ENTITIES
#  define FX_MAX_ENTITIES 16
#endif

#ifndef FX_Z_BUCKETS
#  define FX_Z_BUCKETS 8
#endif

#endif /* MACONDO_FX_ARCH_S1C88_H */
