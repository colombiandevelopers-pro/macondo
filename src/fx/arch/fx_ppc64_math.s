/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_ppc64_math.s - Hand-tuned PowerPC64 (Cell PPU / PS3) ASM overrides.
 *
 * ABI: PPC64 ELF v1 (PS3 PSL1GHT) with function descriptors in .opd.
 * Args in r3..r4, return in r3.
 */

    .section ".text"
    .align 2

/* fx16_t fx_mul88_asm(fx16_t a [r3], fx16_t b [r4]) */
    .globl .fx_mul88_asm
.fx_mul88_asm:
    extsh   %r3, %r3
    extsh   %r4, %r4
    mullw   %r3, %r3, %r4
    srawi   %r3, %r3, 8
    extsh   %r3, %r3
    blr

/* fx32_t fx_mul1616_asm(fx32_t a [r3], fx32_t b [r4]) */
    .globl .fx_mul1616_asm
.fx_mul1616_asm:
    extsw   %r3, %r3
    extsw   %r4, %r4
    mulld   %r3, %r3, %r4       /* single-instruction exact 64-bit product */
    sradi   %r3, %r3, 16
    extsw   %r3, %r3
    blr

    .section ".opd", "aw"
    .align 3
    .globl fx_mul88_asm
fx_mul88_asm:
    .quad .fx_mul88_asm, .TOC.@tocbase, 0

    .globl fx_mul1616_asm
fx_mul1616_asm:
    .quad .fx_mul1616_asm, .TOC.@tocbase, 0
