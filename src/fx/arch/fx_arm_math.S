/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_arm_math.S - Hand-tuned 32-bit ARM (ARMv4T+) ASM overrides.
 *
 * Targets: GBA (ARM7TDMI IWRAM), NDS (ARM9), 3DS (ARM11), GP32 (ARM920T),
 *          N-Gage, PS Vita (Cortex-A9), 3DO (ARM60), Archimedes.
 *
 * ABI: AAPCS (no leading underscore; args in r0..r3, return in r0).
 * Exports expected from backend: g_fx_arm_fb, g_fx_arm_w, g_fx_arm_h.
 */

#if defined(__GBA__) || defined(MACONDO_LIBTONC)
    .section .iwram, "ax", %progbits
#elif defined(MACONDO_NDS)
    .section .itcm, "ax", %progbits
#else
    .text
#endif
    .arm
    .align 2

/* fx16_t fx_mul88_asm(fx16_t a [r0], fx16_t b [r1]) */
    .global fx_mul88_asm
    .type   fx_mul88_asm, %function
fx_mul88_asm:
    mul     r0, r1, r0          /* Rd != Rm required on ARMv4/ARM7TDMI */
    mov     r0, r0, asr #8
    bx      lr

/* fx32_t fx_mul1616_asm(fx32_t a [r0], fx32_t b [r1]) */
    .global fx_mul1616_asm
    .type   fx_mul1616_asm, %function
fx_mul1616_asm:
    smull   r2, r3, r0, r1      /* r3:r2 = signed 32x32 -> 64 */
    mov     r0, r2, lsr #16
    orr     r0, r0, r3, lsl #16 /* middle 32 bits = Q16.16     */
    bx      lr

/* int16_t fx_project_z_asm(int16_t val [r0], uint8_t z_idx [r1]) */
    .global fx_project_z_asm
    .type   fx_project_z_asm, %function
fx_project_z_asm:
    ldr     r2, =fx_inv_z_lut
    and     r1, r1, #0xFF
    mov     r1, r1, lsl #1
    ldrh    r3, [r2, r1]
    mul     r0, r3, r0          /* Rd != Rm required on ARMv4/ARM7TDMI */
    mov     r0, r0, asr #8
    bx      lr

/*
 * void fx_hal_fb_draw_hline_solid(int16_t y [r0], int16_t xl [r1],
 *                                 int16_t xr [r2], uint8_t color [r3])
 * Clipped horizontal span fill with 32-bit word burst writes.
 */
    .global fx_hal_fb_draw_hline_solid
    .type   fx_hal_fb_draw_hline_solid, %function
fx_hal_fb_draw_hline_solid:
    push    {r4, r5, lr}
    cmp     r0, #0
    blt     .L_arm_done
    ldr     r4, =g_fx_arm_h
    ldrh    r4, [r4]
    cmp     r0, r4
    bge     .L_arm_done

    cmp     r1, r2
    movgt   r4, r1
    movgt   r1, r2
    movgt   r2, r4

    cmp     r1, #0
    movlt   r1, #0
    ldr     r4, =g_fx_arm_w
    ldrh    r4, [r4]
    sub     r5, r4, #1
    cmp     r2, r5
    movgt   r2, r5
    cmp     r1, r2
    bgt     .L_arm_done

    ldr     r5, =g_fx_arm_fb
    ldr     r5, [r5]
    cmp     r5, #0
    beq     .L_arm_done

    mla     r5, r0, r4, r5      /* dst = fb + y * w */
    add     r5, r5, r1          /* + xl             */
    sub     r2, r2, r1
    add     r2, r2, #1          /* len = xr - xl + 1 */

    and     r3, r3, #0xFF
    orr     r3, r3, r3, lsl #8
    orr     r3, r3, r3, lsl #16 /* 4-pixel packed word */

    cmp     r2, #8
    blt     .L_arm_bytes

.L_arm_align:
    tst     r5, #3
    beq     .L_arm_words
    strb    r3, [r5], #1
    subs    r2, r2, #1
    bgt     .L_arm_align
    b       .L_arm_done

.L_arm_words:
    subs    r2, r2, #4
    strge   r3, [r5], #4
    bgt     .L_arm_words
    adds    r2, r2, #4
    beq     .L_arm_done

.L_arm_bytes:
    strb    r3, [r5], #1
    subs    r2, r2, #1
    bgt     .L_arm_bytes

.L_arm_done:
    pop     {r4, r5, pc}
