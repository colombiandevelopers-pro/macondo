/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_arm7.h - Chip override hooks for 32-bit ARM targets:
 *   GBA (ARM7TDMI @ 16.78 MHz, IWRAM + DMA3), NDS (ARM946E-S),
 *   3DS (ARM11 MPCore), GP32 (ARM920T), N-Gage (ARM920T),
 *   PS Vita (Cortex-A9), 3DO (ARM60), Playdate/GW_STM32 (Cortex-M7).
 *
 * Toolchain: devkitARM arm-none-eabi-gcc / vitasdk.
 *
 * Places hot GBA routines into 32-bit zero-wait-state IWRAM automatically!
 */

#ifndef MACONDO_FX_ARCH_ARM7_H
#define MACONDO_FX_ARCH_ARM7_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#if defined(__GBA__) || defined(MACONDO_LIBTONC)
#  define FX_IWRAM_CODE __attribute__((section(".iwram"), long_call, noinline))
#elif defined(MACONDO_NDS)
#  define FX_IWRAM_CODE __attribute__((section(".itcm"), long_call, noinline))
#endif

/*
 * Enable real ARMv4T ASM overrides (src/fx/arch/fx_arm_math.S) on ARM-state
 * builds. Thumb-only microcontrollers (Cortex-M) fall back to optimal inline C99
 * (GCC emits single-cycle smull/mul automatically on ARMv7-M).
 */
#if !defined(FX_NO_ARCH_ASM) && !defined(__thumb__) && !defined(__ARM_ARCH_7EM__) && !defined(__ARM_ARCH_6M__)
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#  define FX_HAS_ASM_HLINE
#endif

#endif /* MACONDO_FX_ARCH_ARM7_H */
