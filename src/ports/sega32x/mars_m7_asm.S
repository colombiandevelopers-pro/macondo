! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
! Hand-written Hitachi SH-2 (big-endian) Mode 7 scanline rasterizer (2x1 chunky).
!
! void mars_m7_row_asm(volatile uint32_t *dst32 [r4],
!                      const uint8_t *floor [r5],
!                      int32_t u [r6], int32_t v [r7],
!                      int32_t dux2 [sp+0], int32_t dvx2 [sp+4]);
!
! Renders 80 aligned 32-bit bursts (320 pixels = 160 unique texels doubled
! horizontally) per scanline using SH-2 swap.b / shlr8 / dt / bf/s with ZERO
! bit-shifts inside the inner loop except the single shlr8 for v's high byte.

    .section .text
    .align 2
    .global _mars_m7_row_asm
    .type   _mars_m7_row_asm, %function

_mars_m7_row_asm:
    mov.l   @r15, r1            ! r1 = dux2 (2 * dux)
    mov.l   @(4, r15), r2       ! r2 = dvx2 (2 * dvx)
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15

    mov.l   .L_mask_y, r11      ! r11 = 0x0000FF00
    mov.w   .L_count, r12       ! r12 = 40 pairs of longwords (80 longwords = 320 px)
    mov     #0, r8

.L_loop:
    ! ---- Word 0, Sample 0 ----
    mov     r7, r0
    shlr8   r0
    and     r11, r0
    mov     r6, r3
    swap.w  r3, r3
    extu.b  r3, r3
    or      r3, r0
    mov.b   @(r0, r5), r8
    extu.b  r8, r8
    mov     r8, r9
    shll8   r9
    or      r9, r8
    swap.w  r8, r8
    add     r1, r6
    add     r2, r7
    ! ---- Word 0, Sample 1 ----
    mov     r7, r0
    shlr8   r0
    and     r11, r0
    mov     r6, r3
    swap.w  r3, r3
    extu.b  r3, r3
    or      r3, r0
    mov.b   @(r0, r5), r9
    extu.b  r9, r9
    or      r9, r8
    shll8   r9
    or      r9, r8
    add     r1, r6
    add     r2, r7
    mov.l   r8, @r4

    ! ---- Word 1, Sample 2 ----
    mov     r7, r0
    shlr8   r0
    and     r11, r0
    mov     r6, r3
    swap.w  r3, r3
    extu.b  r3, r3
    or      r3, r0
    mov.b   @(r0, r5), r8
    extu.b  r8, r8
    mov     r8, r9
    shll8   r9
    or      r9, r8
    swap.w  r8, r8
    add     r1, r6
    add     r2, r7
    ! ---- Word 1, Sample 3 ----
    mov     r7, r0
    shlr8   r0
    and     r11, r0
    mov     r6, r3
    swap.w  r3, r3
    extu.b  r3, r3
    or      r3, r0
    mov.b   @(r0, r5), r9
    extu.b  r9, r9
    or      r9, r8
    shll8   r9
    or      r9, r8
    add     r1, r6
    add     r2, r7
    mov.l   r8, @(4, r4)

    dt      r12
    bf/s    .L_loop
    add     #8, r4

    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

    .align 2
.L_mask_y:  .long 0x0000FF00
.L_count:   .word 40
