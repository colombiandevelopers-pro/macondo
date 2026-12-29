/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_ppc32_math.s - Hand-tuned 32-bit PowerPC (Gekko/Broadway/603) ASM overrides.
 *
 * ABI: System V / EABI (no leading underscore; args in r3..r10, return in r3).
 */

    .text
    .align 2

/* fx16_t fx_mul88_asm(fx16_t a [r3], fx16_t b [r4]) */
    .globl fx_mul88_asm
fx_mul88_asm:
    mullw   %r3, %r3, %r4
    srawi   %r3, %r3, 8
    extsh   %r3, %r3
    blr

/* fx32_t fx_mul1616_asm(fx32_t a [r3], fx32_t b [r4]) */
    .globl fx_mul1616_asm
fx_mul1616_asm:
    mullw   %r5, %r3, %r4       /* low 32 bits  */
    mulhw   %r6, %r3, %r4       /* high 32 bits */
    srwi    %r3, %r5, 16
    rlwimi  %r3, %r6, 16, 0, 15 /* merge middle 32 bits -> Q16.16 */
    blr

/* int16_t fx_project_z_asm(int16_t val [r3], uint8_t z_idx [r4]) */
    .globl fx_project_z_asm
fx_project_z_asm:
    rlwinm  %r4, %r4, 1, 23, 30 /* (z_idx & 0xFF) << 1 */
    lis     %r5, fx_inv_z_lut@ha
    la      %r5, fx_inv_z_lut@l(%r5)
    lhzx    %r6, %r5, %r4
    mullw   %r3, %r3, %r6
    srawi   %r3, %r3, 8
    extsh   %r3, %r3
    blr
