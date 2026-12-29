/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_z80.h - Chip override hooks for Z80 / SM83 targets
 * (Master System, Game Gear, SG-1000, MSX, ZX Spectrum, Amstrad CPC,
 *  ColecoVision, PC-88, Game Boy / GBC).
 * Toolchain: SDCC / GBDK-2020 (sdcccall(1)).
 */

#ifndef MACONDO_FX_ARCH_Z80_H
#define MACONDO_FX_ARCH_Z80_H

#define FX_ROM_CONST const
#define FX_FASTCALL

/*
 * Enable hand-tuned Z80 (src/fx/arch/fx_z80_math.s) or SM83
 * (src/fx/arch/fx_sm83_math.s) ASM overrides when not using -DFX_NO_ARCH_ASM.
 */
#ifndef FX_NO_ARCH_ASM
#  if defined(__SDCC_sm83) || defined(__SDCC_gbz80) || defined(MACONDO_GB)
#    define FX_HAS_ASM_MUL88
#    define FX_HAS_ASM_PROJECT_Z
#  elif defined(__SDCC_z80) || defined(MACONDO_SMS) || defined(MACONDO_MSX)
#    define FX_HAS_ASM_MUL88
#    define FX_HAS_ASM_PROJECT_Z
#  endif
#endif

#endif /* MACONDO_FX_ARCH_Z80_H */
