/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_port_matrix.h - Declarative capability matrix for all Macondo ports.
 *
 * Maps every supported 8-bit, 16-bit, 32-bit, and 64-bit target to:
 *   (port_id, bit_width, tier, arch_hdr, asm_file, hal_file, default_caps)
 *
 * Useful for build tooling (tools/build_port.py), diagnostics, and runtime
 * capability verification.
 */

#ifndef MACONDO_FX_PORT_MATRIX_H
#define MACONDO_FX_PORT_MATRIX_H

#include "fx_config.h"

/* X-macro list: FX_PORT(name, bits, tier, arch, asm, hal, note) */
#define MACONDO_FX_PORT_LIST(X) \
    /* ---- 64-bit (FX_TIER_0_64BIT) ---- */ \
    X(desktop_x64, 64, FX_TIER_0_64BIT, "fx_x86_64.h",  "",                "fx_hal_desktop.c",     "SSE2/AVX2 + exact int64 Q16.16") \
    X(switch,      64, FX_TIER_0_64BIT, "fx_arm64.h",   "fx_arm64_math.s", "fx_hal_arm_modern.c",  "AArch64 Cortex-A57 + NEON") \
    X(n64,         64, FX_TIER_0_64BIT, "fx_mips64.h",  "fx_mips64_math.s","fx_hal_n64.c",         "VR4300 + RDP/RSP") \
    X(ps2,         64, FX_TIER_0_64BIT, "fx_mips64.h",  "fx_mips64_math.s","fx_hal_n64.c",         "R5900 EE + GS/VU0") \
    X(ps3,         64, FX_TIER_0_64BIT, "fx_ppc64.h",   "fx_ppc64_math.s", "fx_hal_ppc.c",         "Cell PPU + RSX + PPC64 mulld") \
    X(xbox360,     64, FX_TIER_0_64BIT, "fx_ppc64.h",   "fx_ppc64_math.s", "fx_hal_ppc.c",         "Xenon PPC64 + Xenos") \
    X(android,     64, FX_TIER_0_64BIT, "fx_arm64.h",   "fx_arm64_math.s", "fx_hal_arm_modern.c",  "ARM64 NativeActivity + GLES2") \
    X(portmaster,  64, FX_TIER_0_64BIT, "fx_arm64.h",   "fx_arm64_math.s", "fx_hal_arm_modern.c",  "AArch64 SDL2 + GLES2") \
    /* ---- 32-bit (FX_TIER_1_32BIT) ---- */ \
    X(gba,         32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_gba.c",         "ARM7TDMI IWRAM + DMA3 + Mode 2/4") \
    X(nds,         32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM946E-S ITCM + 3D HW") \
    X(3ds,         32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM11 MPCore + PICA200") \
    X(vita,        32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "Cortex-A9 + SGX543") \
    X(gp32,        32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM920T + linear FB") \
    X(ngage,       32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM920T + linear FB") \
    X(3do,         32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM60 + CEL engine") \
    X(archimedes,  32, FX_TIER_1_32BIT, "fx_arm7.h",    "fx_arm_math.S",   "fx_hal_arm_modern.c",  "ARM2/3 + VIDC") \
    X(playdate,    32, FX_TIER_1_32BIT, "fx_arm7.h",    "",                "fx_hal_arm_modern.c",  "Cortex-M7 Thumb-2") \
    X(gw_stm32,    32, FX_TIER_1_32BIT, "fx_arm7.h",    "",                "fx_hal_arm_modern.c",  "Cortex-M7 Thumb-2") \
    X(saturn,      32, FX_TIER_1_32BIT, "fx_sh2.h",     "fx_sh2_math.s",   "fx_hal_saturn.c",      "Dual SH-2 + VDP1/VDP2 double-buffer") \
    X(sega32x,     32, FX_TIER_1_32BIT, "fx_sh2.h",     "fx_sh2_math.s",   "fx_hal_32x.c",         "Dual SH-2 + 8bpp MARS FB") \
    X(dreamcast,   32, FX_TIER_1_32BIT, "fx_sh4.h",     "fx_sh4_math.s",   "fx_hal_dreamcast.c",   "SH-4 + FPU + PowerVR2") \
    X(ps1,         32, FX_TIER_1_32BIT, "fx_mips32.h",  "fx_mips32_math.s","fx_hal_ps1.c",         "R3000A + GTE + GPU") \
    X(psp,         32, FX_TIER_1_32BIT, "fx_mips32.h",  "fx_mips32_math.s","fx_hal_ps1.c",         "Allegrex + VFPU + GE") \
    X(gamecube,    32, FX_TIER_1_32BIT, "fx_ppc32.h",   "fx_ppc32_math.s", "fx_hal_ppc.c",         "Gekko + GX") \
    X(wii,         32, FX_TIER_1_32BIT, "fx_ppc32.h",   "fx_ppc32_math.s", "fx_hal_ppc.c",         "Broadway + GX") \
    X(pippin,      32, FX_TIER_1_32BIT, "fx_ppc32.h",   "fx_ppc32_math.s", "fx_hal_ppc.c",         "PowerPC 603") \
    X(msdos,       32, FX_TIER_1_32BIT, "fx_x86_32.h",  "fx_x86_32_math.s","fx_hal_dos.c",         "DJGPP 386+ Mode 13h 0xA0000") \
    X(fmtowns,     32, FX_TIER_1_32BIT, "fx_x86_32.h",  "fx_x86_32_math.s","fx_hal_dos.c",         "386SX/DX + sprite/VRAM") \
    X(xbox,        32, FX_TIER_1_32BIT, "fx_x86_32.h",  "fx_x86_32_math.s","fx_hal_desktop.c",     "Pentium III + NV2A") \
    X(vb,          32, FX_TIER_1_32BIT, "fx_v810.h",    "",                "fx_hal_v810.c",        "V810 HW MUL + VIP") \
    X(pcfx,        32, FX_TIER_1_32BIT, "fx_v810.h",    "",                "fx_hal_v810.c",        "V810 HW MUL + HuC6270") \
    X(loopy,       32, FX_TIER_1_32BIT, "fx_sh2.h",     "fx_sh2_math.s",   "fx_hal_saturn.c",      "SH7021 + 8bpp bitmap VRAM") \
    X(wasm,        32, FX_TIER_1_32BIT, "fx_wasm.h",    "",                "fx_hal_desktop.c",     "WebAssembly linear memory + i64") \
    /* ---- 16-bit fast (FX_TIER_2_16BIT_FAST) ---- */ \
    X(genesis,     16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 H-scroll + SAT + C2T DMA") \
    X(segacd,      16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "Dual 68000 + ASIC scale/rot") \
    X(neogeo,      16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 12MHz + HW sprite zoom") \
    X(neogeocd,    16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 12MHz + HW sprite zoom") \
    X(amiga,       16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000/020 + Copper/Blitter") \
    X(cd32,        16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68020 + Akiko C2P") \
    X(atarist,     16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 8MHz + planar") \
    X(x68000,      16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 10MHz + HW sprites") \
    X(jaguar,      16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 + Object List / FB") \
    X(supracan,    16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68000 10.74MHz + UM6618 VDP") \
    X(cdi,         16, FX_TIER_2_16BIT_FAST, "fx_68k.h", "fx_68k_math.s",  "fx_hal_md.c",          "68070 + UCM CLUT7") \
    X(pce,         16, FX_TIER_2_16BIT_FAST, "fx_6502.h","fx_6502_math.s", "fx_hal_pce.c",         "HuC6280 RCR scanline + SAT") \
    /* ---- 16-bit HW / special (FX_TIER_3_16BIT_HW) ---- */ \
    X(snes,        16, FX_TIER_3_16BIT_HW, "fx_65c816.h","fx_65c816_math.asm","fx_hal_snes.c",     "HDMA + Mode 7 + HW MUL (+SuperFX2 opt)") \
    X(wonderswan,  16, FX_TIER_3_16BIT_HW, "fx_ia16.h",  "fx_ia16_math.s", "fx_hal_dos.c",         "V30MZ IA-16") \
    X(pc98,        16, FX_TIER_3_16BIT_HW, "fx_ia16.h",  "fx_ia16_math.s", "fx_hal_dos.c",         "80286/386 IA-16") \
    X(ti99,        16, FX_TIER_3_16BIT_HW, "fx_tms9900.h","",              "fx_hal_nes.c",         "TMS9900 HW MPY + TMS9918A") \
    /* ---- 8-bit (FX_TIER_4_8BIT) ---- */ \
    X(nes,          8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "MMC3 IRQ + OAM LOD (zero-FB)") \
    X(c64,          8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "VIC-II raster IRQ + sprites") \
    X(vic20,        8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "6502 tile/char") \
    X(apple2,       8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "6502 wireframe/iso") \
    X(atari8bit,    8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "ANTIC DLI + P/M sprites") \
    X(atari,        8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "6502/6502C Atari cfg family") \
    X(bbc,          8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "6502 2MHz wireframe/iso") \
    X(nano,         8, FX_TIER_4_8BIT, "fx_6502.h",  "fx_6502_math.s", "fx_hal_nes.c",             "6507 Atari 2600 nano kernel") \
    X(sms,          8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "VDP Line IRQ + SAT LOD") \
    X(gamegear,     8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "VDP Line IRQ + SAT LOD") \
    X(gb,           8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_sm83_math.s", "fx_hal_8bit_z80.c",        "STAT LYC + OAM LOD") \
    X(gbc,          8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_sm83_math.s", "fx_hal_8bit_z80.c",        "STAT LYC + 8.38MHz double-speed") \
    X(msx,          8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "TMS9918/V9938 tiles/sprites") \
    X(zx,           8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "Z80 wireframe/iso") \
    X(cpc,          8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "Z80 CRTC tiles/iso") \
    X(pc88,         8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "Z80 GVRAM 3-bitplane") \
    X(astrocade,    8, FX_TIER_4_8BIT, "fx_z80.h",   "fx_z80_math.s",  "fx_hal_8bit_z80.c",        "Z80 160x102 2bpp") \
    X(coco,         8, FX_TIER_4_8BIT, "fx_z80.h",   "",               "fx_hal_8bit_z80.c",        "6809/GIME 160x192 2bpp (portable C)") \
    X(channelf,     8, FX_TIER_4_8BIT, "fx_z80.h",   "",               "fx_hal_8bit_z80.c",        "F8 minimal PoC (zero-FB)") \
    X(odyssey2,     8, FX_TIER_4_8BIT, "fx_z80.h",   "",               "fx_hal_8bit_z80.c",        "8048 minimal PoC (zero-FB)") \
    X(vmu,          8, FX_TIER_4_8BIT, "fx_z80.h",   "",               "fx_hal_8bit_z80.c",        "LC8670 48x32 1bpp (zero-FB)") \
    X(pokemini,     8, FX_TIER_4_8BIT, "fx_s1c88.h", "",               "fx_hal_8bit_z80.c",        "S1C88 HW MLT + 96x64 1bpp")

#endif /* MACONDO_FX_PORT_MATRIX_H */
