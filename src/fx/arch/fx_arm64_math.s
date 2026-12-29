/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_arm64_math.s - Hand-tuned AArch64 ASM overrides.
 *
 * Targets: Nintendo Switch, Android ARM64, Linux/macOS ARM64.
 * ABI: AAPCS64 (no leading underscore; args in w0/x0.., return in w0/x0).
 */

    .text
    .align 2

/* fx16_t fx_mul88_asm(fx16_t a [w0], fx16_t b [w1]) */
    .global fx_mul88_asm
    .type   fx_mul88_asm, %function
fx_mul88_asm:
    sxth    w0, w0
    sxth    w1, w1
    mul     w0, w0, w1
    asr     w0, w0, #8
    sxth    w0, w0
    ret

/* fx32_t fx_mul1616_asm(fx32_t a [w0], fx32_t b [w1]) */
    .global fx_mul1616_asm
    .type   fx_mul1616_asm, %function
fx_mul1616_asm:
    smull   x0, w0, w1          /* exact signed 32x32 -> 64 */
    asr     x0, x0, #16
    ret

/* int16_t fx_project_z_asm(int16_t val [w0], uint8_t z_idx [w1]) */
    .global fx_project_z_asm
    .type   fx_project_z_asm, %function
fx_project_z_asm:
    adrp    x2, fx_inv_z_lut
    add     x2, x2, :lo12:fx_inv_z_lut
    and     w1, w1, #0xFF
    ldrh    w3, [x2, x1, lsl #1]
    sxth    w0, w0
    mul     w0, w0, w3
    asr     w0, w0, #8
    sxth    w0, w0
    ret
