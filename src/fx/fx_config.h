/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_config.h - Target chip tier detection, ABI qualifiers, and ASM hook flags.
 *
 * Pure C99 configuration shared across:
 *   - 64-bit (x86_64, AArch64/Switch, MIPS64/N64/PS2, PPC64/PS3)
 *   - 32-bit (ARM7/GBA, ARM9/NDS/GP32, Cortex/Playdate/3DS/Vita, SH-2/Saturn/32X,
 *             SH-4/Dreamcast, MIPS32/PS1/PSP, PPC32/GC/Wii/Pippin, x86/DOS, V810)
 *   - 16-bit (68000/Mega Drive/Neo Geo/Amiga/Atari ST/X68000/Sega CD,
 *             65c816/SNES/Super FX/SA-1, HuC6280/PCE, IA-16/WonderSwan/PC-98,
 *             TMS9900/TI-99)
 *   - 8-bit  (6502/NES/C64/Apple II/Atari/BBC/VIC-20/Lynx, Z80/SMS/GG/MSX/ZX/CPC,
 *             SM83/GB/GBC, S1C88/Pokemon Mini)
 *
 * Any port may override individual primitives by defining FX_HAS_ASM_* in its
 * compiler flags or architecture header (src/fx/arch/fx_*.h). Define
 * FX_NO_ARCH_ASM to force pure portable C99 fallback on any target.
 */

#ifndef MACONDO_FX_CONFIG_H
#define MACONDO_FX_CONFIG_H

#ifdef MACONDO_SGDK
#include "../ports/genesis/sgdk_stdint.h"
#elif defined(__TMS9900__) || defined(__tms9900__) || defined(MACONDO_TI99)
typedef signed char    int8_t;
typedef unsigned char  uint8_t;
typedef signed short   int16_t;
typedef unsigned short uint16_t;
typedef signed long    int32_t;
typedef unsigned long  uint32_t;
#else
#include <stdint.h>
#endif

/* -------------------------------------------------------------------------- */
/* Console capability tiers                                                   */
/* -------------------------------------------------------------------------- */
#define FX_TIER_0_64BIT       0 /* x86_64, AArch64/Switch, N64, PS2, PS3      */
#define FX_TIER_1_32BIT       1 /* GBA, 32X, Saturn, PS1, PSP, DC, GC/Wii,    */
                                /* NDS, 3DS, Vita, DOS, VB, PC-FX, 3DO, etc.  */
#define FX_TIER_2_16BIT_FAST  2 /* Mega Drive/Genesis, Neo Geo, Amiga, X68k,  */
                                /* Atari ST, Sega CD, PC Engine (HuC6280)     */
#define FX_TIER_3_16BIT_HW    3 /* SNES (sin coprocesador), WonderSwan Color, */
                                /* PC-98 (16-bit), TI-99/4A                   */
#define FX_TIER_4_8BIT        4 /* NES, SMS, GG, GB/GBC, C64, MSX, ZX, CPC,   */
                                /* Apple II, Atari 8b, BBC, Pokemon Mini      */

/* Auto-detect target tier from Macondo / SDK / compiler defines */
#ifndef FX_TARGET_TIER
#  if defined(__x86_64__) || defined(_M_X64) || defined(__aarch64__) || \
      defined(_M_ARM64) || defined(__mips64) || defined(__powerpc64__) || \
      defined(__ppc64__) || defined(MACONDO_SWITCH) || defined(MACONDO_N64) || \
      defined(MACONDO_PS2) || defined(MACONDO_PS3) || defined(MACONDO_XBOX360) || \
      defined(MACONDO_ANDROID) || defined(MACONDO_PORTMASTER)
#    define FX_TARGET_TIER FX_TIER_0_64BIT
#  elif defined(MACONDO_LIBTONC) || defined(__GBA__) || defined(__arm__) || \
        defined(__thumb__) || defined(_SH2) || defined(__sh__) || \
        defined(MACONDO_SATURN) || defined(MACONDO_32X) || \
        defined(MACONDO_DREAMCAST) || defined(MACONDO_PS1) || \
        defined(MACONDO_PSP) || defined(__mips__) || defined(__PPC__) || \
        defined(__powerpc__) || defined(MACONDO_GAMECUBE) || \
        defined(MACONDO_WII) || defined(MACONDO_PIPPIN) || \
        defined(MACONDO_NDS) || defined(MACONDO_3DS) || \
        defined(MACONDO_VITA) || defined(MACONDO_GP32) || \
        defined(MACONDO_PLAYDATE) || defined(MACONDO_3DO) || \
        defined(MACONDO_VB) || defined(MACONDO_PCFX) || defined(MACONDO_LOOPY) || \
        defined(__v810__) || \
        defined(__DJGPP__) || defined(MACONDO_MSDOS) || defined(__i386__) || \
        defined(__wasm__) || defined(_WIN32) || defined(__linux__) || \
        defined(__APPLE__)
#    define FX_TARGET_TIER FX_TIER_1_32BIT
#  elif defined(MACONDO_SGDK) || defined(__M68000__) || defined(__mc68000__) || \
        defined(__m68k__) || defined(MACONDO_NEOGEO) || defined(MACONDO_SEGACD) || \
        defined(MACONDO_AMIGA) || defined(MACONDO_ATARIST) || \
        defined(MACONDO_X68000) || defined(MACONDO_PCE) || defined(__HUC__) || \
        defined(MACONDO_JAGUAR) || defined(MACONDO_SUPRACAN) || defined(MACONDO_CDI)
#    define FX_TARGET_TIER FX_TIER_2_16BIT_FAST
#  elif defined(MACONDO_PVS) || defined(__SNES__) || defined(__WONDERSWAN__) || \
        defined(__ia16__) || defined(MACONDO_PC98) || defined(__TMS9900__) || \
        defined(MACONDO_TI99)
#    define FX_TARGET_TIER FX_TIER_3_16BIT_HW
#  elif defined(__CC65__) || defined(__SDCC) || defined(__SDCC_z80) || \
        defined(__SDCC_sm83) || defined(MACONDO_NES) || defined(MACONDO_GB) || \
        defined(MACONDO_SMS) || defined(MACONDO_C64) || defined(MACONDO_MSX) || \
        defined(MACONDO_ZX) || defined(MACONDO_CPC) || defined(MACONDO_APPLE2) || \
        defined(MACONDO_ATARI) || defined(MACONDO_BBC) || \
        defined(MACONDO_POKEMINI) || defined(MACONDO_PC88) || \
        defined(MACONDO_ASTROCADE) || defined(MACONDO_COCO)
#    define FX_TARGET_TIER FX_TIER_4_8BIT
#  else
#    define FX_TARGET_TIER FX_TIER_2_16BIT_FAST
#  endif
#endif

/* -------------------------------------------------------------------------- */
/* Native 64-bit integer math availability (avoid slow soft-64 on 8/16-bit)   */
/* -------------------------------------------------------------------------- */
#ifndef FX_HAS_INT64
#  if defined(__x86_64__) || defined(_M_X64) || defined(__aarch64__) || \
      defined(_M_ARM64) || defined(__mips64) || defined(__powerpc64__) || \
      defined(__ppc64__) || defined(__LP64__) || defined(_WIN64)
#    define FX_HAS_INT64 1
#  else
#    define FX_HAS_INT64 0
#  endif
#endif

/* -------------------------------------------------------------------------- */
/* Architecture-specific hook headers (order: specific / 64-bit first!)       */
/* -------------------------------------------------------------------------- */
#ifndef FX_NO_ARCH_HEADER
#  if defined(__x86_64__) || defined(_M_X64)
#    include "arch/fx_x86_64.h"
#  elif defined(__aarch64__) || defined(_M_ARM64) || defined(MACONDO_SWITCH) || \
        defined(MACONDO_ANDROID) || defined(MACONDO_PORTMASTER)
#    include "arch/fx_arm64.h"
#  elif defined(__powerpc64__) || defined(__ppc64__) || defined(MACONDO_PS3) || \
        defined(MACONDO_XBOX360)
#    include "arch/fx_ppc64.h"
#  elif defined(__mips64) || defined(MACONDO_N64) || defined(MACONDO_PS2)
#    include "arch/fx_mips64.h"
#  elif defined(__PPC__) || defined(__powerpc__) || defined(MACONDO_GAMECUBE) || \
        defined(MACONDO_WII) || defined(MACONDO_PIPPIN)
#    include "arch/fx_ppc32.h"
#  elif defined(__mips__) || defined(MACONDO_PS1) || defined(MACONDO_PSP)
#    include "arch/fx_mips32.h"
#  elif defined(__SH4__) || defined(__SH4_SINGLE__) || defined(__SH4_SINGLE_ONLY__) || \
        defined(MACONDO_DREAMCAST)
#    include "arch/fx_sh4.h"
#  elif defined(_SH2) || defined(__sh__) || defined(MACONDO_SATURN) || \
        defined(MACONDO_32X) || defined(MACONDO_LOOPY)
#    include "arch/fx_sh2.h"
#  elif defined(MACONDO_LIBTONC) || defined(__GBA__) || defined(__arm__) || \
        defined(__thumb__) || defined(MACONDO_NDS) || defined(MACONDO_3DS) || \
        defined(MACONDO_VITA) || defined(MACONDO_GP32) || defined(MACONDO_PLAYDATE) || \
        defined(MACONDO_3DO) || defined(MACONDO_NGAGE)
#    include "arch/fx_arm7.h"
#  elif defined(__v810__) || defined(MACONDO_VB) || defined(MACONDO_PCFX)
#    include "arch/fx_v810.h"
#  elif defined(__wasm__) || defined(MACONDO_WASM)
#    include "arch/fx_wasm.h"
#  elif defined(__DJGPP__) || defined(__i386__) || defined(_M_IX86) || defined(MACONDO_MSDOS)
#    include "arch/fx_x86_32.h"
#  elif defined(__ia16__) || defined(__WONDERSWAN__) || defined(MACONDO_PC98)
#    include "arch/fx_ia16.h"
#  elif defined(__TMS9900__) || defined(MACONDO_TI99)
#    include "arch/fx_tms9900.h"
#  elif defined(MACONDO_SGDK) || defined(__M68000__) || defined(__mc68000__) || \
        defined(__m68k__) || defined(MACONDO_NEOGEO) || defined(MACONDO_SEGACD) || \
        defined(MACONDO_AMIGA) || defined(MACONDO_ATARIST) || defined(MACONDO_X68000) || \
        defined(MACONDO_JAGUAR) || defined(MACONDO_SUPRACAN) || defined(MACONDO_CDI)
#    include "arch/fx_68k.h"
#  elif defined(MACONDO_PVS) || defined(__SNES__)
#    include "arch/fx_65c816.h"
#  elif defined(MACONDO_POKEMINI)
#    include "arch/fx_s1c88.h"
#  elif defined(__CC65__) || defined(MACONDO_NES) || defined(MACONDO_C64) || \
        defined(MACONDO_APPLE2) || defined(MACONDO_ATARI) || defined(MACONDO_BBC) || \
        defined(MACONDO_PCE)
#    include "arch/fx_6502.h"
#  elif defined(__SDCC) || defined(__SDCC_z80) || defined(__SDCC_sm83) || \
        defined(MACONDO_GB) || defined(MACONDO_SMS) || defined(MACONDO_MSX) || \
        defined(MACONDO_ZX) || defined(MACONDO_CPC) || defined(MACONDO_PC88) || \
        defined(MACONDO_ASTROCADE) || defined(MACONDO_COCO)
#    include "arch/fx_z80.h"
#  elif defined(_WIN32)
#    include "arch/fx_x86_64.h"
#  endif
#endif /* FX_NO_ARCH_HEADER */

/* -------------------------------------------------------------------------- */
/* Compiler / memory qualifiers with safe C99 defaults                        */
/* -------------------------------------------------------------------------- */
#ifndef FX_ROM_CONST
#  define FX_ROM_CONST const
#endif

#ifndef FX_FASTCALL
#  define FX_FASTCALL
#endif

#ifndef FX_IWRAM_CODE
#  define FX_IWRAM_CODE
#endif

#ifndef FX_ALIGN4
#  if defined(__GNUC__) || defined(__clang__)
#    define FX_ALIGN4 __attribute__((aligned(4)))
#  else
#    define FX_ALIGN4
#  endif
#endif

#ifndef FX_ALIGN8
#  if defined(__GNUC__) || defined(__clang__)
#    define FX_ALIGN8 __attribute__((aligned(8)))
#  else
#    define FX_ALIGN8
#  endif
#endif

#ifndef FX_INLINE
#  if defined(__CC65__) || defined(__SDCC) || defined(__PVS__) || defined(MACONDO_PVS)
#    define FX_INLINE static
#  elif defined(__GNUC__) || defined(__clang__)
#    define FX_INLINE static inline
#  else
#    define FX_INLINE static
#  endif
#endif

/* Default framebuffer budget by tier (may be overridden per port) */
#ifndef FX_FB_WIDTH
#  if FX_TARGET_TIER == FX_TIER_0_64BIT
#    define FX_FB_WIDTH  320
#    define FX_FB_HEIGHT 240
#  elif FX_TARGET_TIER == FX_TIER_1_32BIT
#    define FX_FB_WIDTH  240
#    define FX_FB_HEIGHT 160
#  elif FX_TARGET_TIER == FX_TIER_2_16BIT_FAST
#    define FX_FB_WIDTH  128
#    define FX_FB_HEIGHT 112
#  elif FX_TARGET_TIER == FX_TIER_3_16BIT_HW
#    define FX_FB_WIDTH  112
#    define FX_FB_HEIGHT 96
#  else
#    define FX_FB_WIDTH  0
#    define FX_FB_HEIGHT 0
#  endif
#endif

/* Maximum entities handled by bucket-sort Z-sorting per frame */
#ifndef FX_MAX_ENTITIES
#  if FX_TARGET_TIER == FX_TIER_0_64BIT
#    define FX_MAX_ENTITIES 128
#  elif FX_TARGET_TIER == FX_TIER_4_8BIT
#    define FX_MAX_ENTITIES 24
#  elif FX_TARGET_TIER == FX_TIER_3_16BIT_HW
#    define FX_MAX_ENTITIES 48
#  else
#    define FX_MAX_ENTITIES 64
#  endif
#endif

/* Number of depth buckets for O(n) Z-sorting (power of two recommended) */
#ifndef FX_Z_BUCKETS
#  if FX_TARGET_TIER == FX_TIER_0_64BIT
#    define FX_Z_BUCKETS 64
#  elif FX_TARGET_TIER == FX_TIER_4_8BIT
#    define FX_Z_BUCKETS 16
#  else
#    define FX_Z_BUCKETS 32
#  endif
#endif

/* Maximum Z index covered by inv_z LUT */
#ifndef FX_INV_Z_SIZE
#  define FX_INV_Z_SIZE 256
#endif

/* Sine table size (must be power of two) */
#ifndef FX_TRIG_SIZE
#  define FX_TRIG_SIZE 256
#endif

#define FX_TRIG_MASK (FX_TRIG_SIZE - 1)

/* Optional capability bitmask returned by fx_hal_caps() */
#define FX_CAP_TILE_SPRITE   (1u << 0)
#define FX_CAP_SCANLINE_IRQ  (1u << 1)
#define FX_CAP_SCANLINE_HDMA (1u << 2)
#define FX_CAP_AFFINE_HW     (1u << 3)
#define FX_CAP_FRAMEBUFFER   (1u << 4)
#define FX_CAP_DMA_PRESENT   (1u << 5)
#define FX_CAP_ASM_MATH      (1u << 6)
#define FX_CAP_ASM_RASTER    (1u << 7)
#define FX_CAP_COPROC        (1u << 8)  /* Super FX, SA-1, Sega 32X SH-2, etc. */
#define FX_CAP_FPU           (1u << 9)  /* Hardware FPU available              */
#define FX_CAP_SIMD          (1u << 10) /* SSE2 / NEON / AltiVec / VU0 / VMX   */
#define FX_CAP_HW_POLY       (1u << 11) /* HW polygon raster (GTE/RDP/PVR/GS)  */
#define FX_CAP_CHUNK2TILE    (1u << 12) /* C2P / Chunky-to-Tile path           */
#define FX_CAP_LINE_SCROLL   (1u << 13) /* HW per-line H-scroll table          */
#define FX_CAP_SPRITE_SCALE  (1u << 14) /* HW sprite zoom / affine scaling     */
#define FX_CAP_64BIT         (1u << 15) /* Native 64-bit integer datapath      */

#endif /* MACONDO_FX_CONFIG_H */
