! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
!
! fx_sh4_math.s - Hand-tuned Hitachi SH-4 (little-endian) ASM overrides.
!
! Target: Sega Dreamcast (SH-4 @ 200 MHz, PowerVR2).
! ABI: sh-elf-gcc (leading underscore; args in r4..r7, return in r0).

    .text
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
    mov.l   .L_sh4_lut, r1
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

! void fx_hal_fb_draw_hline_solid(int16_t y [r4], int16_t xl [r5],
!                                 int16_t xr [r6], uint8_t color [r7])
    .global _fx_hal_fb_draw_hline_solid
    .type   _fx_hal_fb_draw_hline_solid, %function
_fx_hal_fb_draw_hline_solid:
    exts.w  r4, r4
    exts.w  r5, r5
    exts.w  r6, r6
    mov.l   .L_sh4_h, r1
    mov.w   @r1, r1
    cmp/pz  r4
    bf      .L_sh4_done
    cmp/ge  r1, r4
    bt      .L_sh4_done

    cmp/gt  r6, r5
    bf      .L_sh4_noswap
    mov     r5, r0
    mov     r6, r5
    mov     r0, r6
.L_sh4_noswap:
    mov.l   .L_sh4_w, r2
    mov.w   @r2, r2
    cmp/pz  r5
    bt      .L_sh4_xl_ok
    mov     #0, r5
.L_sh4_xl_ok:
    mov     r2, r3
    add     #-1, r3
    cmp/gt  r3, r6
    bf      .L_sh4_xr_ok
    mov     r3, r6
.L_sh4_xr_ok:
    cmp/gt  r6, r5
    bt      .L_sh4_done

    mulu.w  r4, r2
    sts     macl, r0
    mov.l   .L_sh4_fb, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      .L_sh4_done
    add     r0, r1
    add     r5, r1

    sub     r5, r6
    add     #1, r6              ! len

    ! Pack color into r7 (4 bytes)
    extu.b  r7, r7
    mov     r7, r0
    shll8   r0
    or      r0, r7
    mov     r7, r0
    shll16  r0
    or      r0, r7

    mov     #8, r0
    cmp/ge  r0, r6
    bf      .L_sh4_bytes
.L_sh4_align:
    mov     r1, r0
    tst     #3, r0
    bt      .L_sh4_words
    mov.b   r7, @r1
    dt      r6
    bf/s    .L_sh4_align
    add     #1, r1
    bra     .L_sh4_done
    nop
.L_sh4_words:
    mov     r6, r2
    shlr2   r2
    tst     r2, r2
    bt      .L_sh4_tail
.L_sh4_wloop:
    mov.l   r7, @r1
    dt      r2
    bf/s    .L_sh4_wloop
    add     #4, r1
.L_sh4_tail:
    mov     r6, r0
    and     #3, r0
    mov     r0, r6
    tst     r6, r6
    bt      .L_sh4_done
.L_sh4_bytes:
    mov.b   r7, @r1
    dt      r6
    bf/s    .L_sh4_bytes
    add     #1, r1
.L_sh4_done:
    rts
    nop

    .align 2
.L_sh4_lut:
    .long _fx_inv_z_lut
.L_sh4_fb:
    .long _g_fx_sh4_fb
.L_sh4_w:
    .long _g_fx_sh4_w
.L_sh4_h:
    .long _g_fx_sh4_h
