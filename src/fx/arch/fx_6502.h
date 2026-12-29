/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_6502.h - Chip override hooks for 6502 / 65C02 / HuC6280 targets
 * (NES, C64, VIC-20, Plus/4, Apple II, Atari 8b/5200/7800, BBC, Oric, X16,
 *  Atari Lynx, Watara Supervision, PC Engine).
 * Toolchain: cc65 / ca65 (see existing ASM patterns in src/ports/nes/).
 */

#ifndef MACONDO_FX_ARCH_6502_H
#define MACONDO_FX_ARCH_6502_H

#define FX_FASTCALL  __fastcall__
#define FX_ROM_CONST const

/*
 * Enable hand-written 6502 ASM hooks (src/fx/arch/fx_6502_math.s) when
 * not compiling with -DFX_NO_ARCH_ASM. Uses zero-page scratch for ~35%
 * faster Q8.8 fixed-point multiply and 1/z perspective projection.
 */
#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_PROJECT_Z
#endif

#endif /* MACONDO_FX_ARCH_6502_H */
