/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_arm64.h - Chip override hooks for 64-bit AArch64 targets:
 *   Nintendo Switch (Cortex-A57), Android ARM64, macOS/Linux ARM64.
 * Toolchain: devkitA64 aarch64-none-elf-gcc / clang.
 */

#ifndef MACONDO_FX_ARCH_ARM64_H
#define MACONDO_FX_ARCH_ARM64_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#ifndef FX_NO_ARCH_ASM
#  define FX_HAS_ASM_MUL88
#  define FX_HAS_ASM_MUL1616
#  define FX_HAS_ASM_PROJECT_Z
#endif

#endif /* MACONDO_FX_ARCH_ARM64_H */
