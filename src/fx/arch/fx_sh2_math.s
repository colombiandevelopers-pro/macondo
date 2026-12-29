! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
!
! fx_sh2_math.s - Hand-tuned Hitachi SH-2 (big-endian) ASM overrides.
!
! Targets: Sega Saturn (Dual SH-2 @ 28.6 MHz), Sega 32X (Dual SH-2 @ 23 MHz).
!
! Hardware used:
!   - muls.w  : 16x16 -> 32-bit signed multiply into MACL
!   - dmuls.l : 32x32 -> 64-bit signed multiply into MACH:MACL
!   - xtrct   : single-cycle middle 32-bit extraction for Q16.16 results
!
! ABI: Yaul sh2eb-elf-gcc (leading underscore; args in r4..r7, return in r0).

    .section .text
    .align 2

! fx16_t fx_mul88_asm(fx16_t a [r4], fx16_t b [r5])
    .global _fx_mul88_asm
    .type   _fx_mul88_asm, %function
_fx_mul88_asm:
    exts.w  r4, r4
    exts.w  r5, r5
    muls.w  r4, r5
    sts     macl, r0
    shlr8   r0
    exts.w  r0, r0
    rts
    nop

! fx32_t fx_mul1616_asm(fx32_t a [r4], fx32_t b [r5])
    .global _fx_mul1616_asm
    .type   _fx_mul1616_asm, %function
_fx_mul1616_asm:
    dmuls.l r4, r5
    sts     mach, r1
    sts     macl, r0
    xtrct   r1, r0
    rts
    nop

! int16_t fx_project_z_asm(int16_t val [r4], uint8_t z_idx [r5])
    .global _fx_project_z_asm
    .type   _fx_project_z_asm, %function
_fx_project_z_asm:
    extu.b  r5, r5
    shll    r5
    mov.l   .L_lut, r1
    add     r5, r1
    mov.w   @r1, r2
    extu.w  r2, r2
    exts.w  r4, r4
    muls.w  r4, r2
    sts     macl, r0
    shlr8   r0
    exts.w  r0, r0
    rts
    nop

! void fx_hal_fb_draw_hline_solid(int16_t y [r4], int16_t x_left [r5],
!                                 int16_t x_right [r6], uint8_t color [r7])
! Clipped span fill using 32-bit longword bursts for spans >= 8 pixels.
    .global _fx_hal_fb_draw_hline_solid
    .type   _fx_hal_fb_draw_hline_solid, %function
_fx_hal_fb_draw_hline_solid:
    exts.w  r4, r4
    exts.w  r5, r5
    exts.w  r6, r6
    mov.l   .L_h, r1
    mov.w   @r1, r1
    cmp/pz  r4
    bf      .L_done
    cmp/ge  r1, r4
    bt      .L_done

    cmp/gt  r6, r5
    bf      .L_no_swap
    mov     r5, r0
    mov     r6, r5
    mov     r0, r6
.L_no_swap:
    mov.l   .L_w, r2
    mov.w   @r2, r2
    cmp/pz  r5
    bt      .L_xl_ok
    mov     #0, r5
.L_xl_ok:
    mov     r2, r3
    add     #-1, r3
    cmp/gt  r3, r6
    bf      .L_xr_ok
    mov     r3, r6
.L_xr_ok:
    cmp/gt  r6, r5
    bt      .L_done

    mulu.w  r4, r2
    sts     macl, r0
    mov.l   .L_fb, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      .L_done
    add     r0, r1
    add     r5, r1

    sub     r5, r6
    add     #1, r6              ! len

    extu.b  r7, r7
    mov     r7, r0
    shll8   r0
    or      r0, r7
    mov     r7, r0
    shll16  r0
    or      r0, r7              ! 4-pixel packed color

    mov     #8, r0
    cmp/ge  r0, r6
    bf      .L_bytes
.L_align:
    mov     r1, r0
    tst     #3, r0
    bt      .L_words
    mov.b   r7, @r1
    dt      r6
    bf/s    .L_align
    add     #1, r1
    bra     .L_done
    nop
.L_words:
    mov     r6, r2
    shlr2   r2
    tst     r2, r2
    bt      .L_tail
.L_wloop:
    mov.l   r7, @r1
    dt      r2
    bf/s    .L_wloop
    add     #4, r1
.L_tail:
    mov     r6, r0
    and     #3, r0
    mov     r0, r6
    tst     r6, r6
    bt      .L_done
.L_bytes:
    mov.b   r7, @r1
    dt      r6
    bf/s    .L_bytes
    add     #1, r1

.L_done:
    rts
    nop

    .align 2
.L_lut:
    .long _fx_inv_z_lut
.L_fb:
    .long _g_saturn_fx_fb
.L_w:
    .long _g_saturn_fx_w
.L_h:
    .long _g_saturn_fx_h
