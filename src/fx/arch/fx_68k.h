/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_68k.h - Chip override hooks for Motorola 68000 / 68020 targets
 * (Mega Drive / Genesis, Neo Geo, Neo Geo CD, Sega CD, Amiga, CD32,
 *  Atari ST, Sharp X68000).
 * Toolchain: m68k-elf-gcc / SGDK.
 *
 * Enables real 68000 ASM routines in src/fx/arch/fx_68k_math.s:
 *   - fx_mul88_asm      : muls.w + asr.l #8 (single hardware multiply!)
 *   - fx_mul1616_asm    : partial products Q16.16 (avoids __mulsi3!)
 *   - fx_project_z_asm  : LUT load + muls.w + asr.l #8
 *   - fx_hal_fb_draw_hline_solid : fast 4-byte unrolled span fill
 *   - fx_md_c2t_row_asm : Chunky-to-Tile 4bpp Mega Drive VDP converter
 */

#ifndef MACONDO_FX_ARCH_68K_H
#define MACONDO_FX_ARCH_68K_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#  define FX_HAS_ASM_HLINE
#  define FX_HAS_ASM_MD_C2T
#endif

#ifdef FX_HAS_ASM_MD_C2T
extern void fx_md_c2t_row_asm(const uint8_t *src8, uint32_t *dst_tile_row);
#endif

#endif /* MACONDO_FX_ARCH_68K_H */
