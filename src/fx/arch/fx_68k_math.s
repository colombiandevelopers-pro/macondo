/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_68k_math.s - Hand-tuned Motorola 68000 ASM overrides.
 *
 * Targets: Sega Mega Drive/Genesis, Neo Geo, Neo Geo CD, Sega CD,
 *          Amiga, CD32, Atari ST, Sharp X68000.
 *
 * ABI: GCC m68k-elf cdecl (32-bit stack slots, return in %d0).
 * Exports g_fx_68k_fb / g_fx_68k_w / g_fx_68k_h expected from fx_hal_md.c.
 */

    .text
    .align  2

/* fx16_t fx_mul88_asm(fx16_t a, fx16_t b) */
    .globl  fx_mul88_asm
fx_mul88_asm:
    move.w  6(%sp), %d0         /* a (low 16 bits of arg0)               */
    muls.w  10(%sp), %d0        /* d0.l = a * b (signed 16x16 -> 32)     */
    asr.l   #8, %d0             /* Q8.8 shift                            */
    rts

/*
 * fx32_t fx_mul1616_asm(fx32_t a, fx32_t b)
 * Shift-split Q16.16 using muls.w on the upper 24->16 significant bits:
 * (a >> 8) * (b >> 8). Avoids slow 32x32 __mulsi3 software libcall!
 */
    .globl  fx_mul1616_asm
fx_mul1616_asm:
    move.l  4(%sp), %d0
    asr.l   #8, %d0
    move.l  8(%sp), %d1
    asr.l   #8, %d1
    muls.w  %d1, %d0            /* 16x16 -> 32-bit signed Q16.16         */
    rts

/* int16_t fx_project_z_asm(int16_t val, uint8_t z_idx) */
    .globl  fx_project_z_asm
fx_project_z_asm:
    moveq   #0, %d1
    move.b  11(%sp), %d1        /* z_idx (uint8_t in 32-bit stack slot)  */
    add.w   %d1, %d1            /* * sizeof(uint16_t)                    */
    lea     fx_inv_z_lut, %a0
    move.w  0(%a0, %d1.w), %d0  /* inv_z (Q8.8)                          */
    muls.w  6(%sp), %d0         /* val * inv_z (signed 16x16 -> 32)      */
    asr.l   #8, %d0             /* >> 8                                  */
    rts

/*
 * void fx_hal_fb_draw_hline_solid(int16_t y, int16_t xl, int16_t xr, uint8_t color)
 * Fast clipped horizontal span fill using longword (4-pixel) writes.
 */
    .globl  fx_hal_fb_draw_hline_solid
fx_hal_fb_draw_hline_solid:
    move.l  %d2, -(%sp)
    move.w  10(%sp), %d0        /* y  (shifted +4)                       */
    bmi     .Lh_done
    move.w  g_fx_68k_h, %d2
    cmp.w   %d2, %d0
    bge     .Lh_done

    move.w  14(%sp), %d1        /* xl                                    */
    move.w  18(%sp), %d2        /* xr                                    */
    cmp.w   %d2, %d1
    ble.s   .Lh_noswap
    exg     %d1, %d2
.Lh_noswap:
    tst.w   %d1
    bpl.s   .Lh_xl_ok
    moveq   #0, %d1
.Lh_xl_ok:
    move.l  %d3, -(%sp)
    move.w  g_fx_68k_w, %d3
    subq.w  #1, %d3
    cmp.w   %d3, %d2
    ble.s   .Lh_xr_ok
    move.w  %d3, %d2
.Lh_xr_ok:
    cmp.w   %d2, %d1
    bgt.s   .Lh_done3

    /* dst = g_fx_68k_fb + y * w + xl */
    addq.w  #1, %d3             /* d3 = w                                */
    mulu.w  %d3, %d0            /* d0.l = y * w                          */
    movea.l g_fx_68k_fb, %a0
    adda.l  %d0, %a0
    adda.w  %d1, %a0

    /* count = xr - xl + 1 */
    sub.w   %d1, %d2            /* d2 = count - 1                        */
    moveq   #0, %d0
    move.b  27(%sp), %d0        /* color (shifted +8)                    */

    /* Align odd start address */
    move.w  %a0, %d1
    btst    #0, %d1
    beq.s   .Lh_aligned
    move.b  %d0, (%a0)+
    subq.w  #1, %d2
    bmi.s   .Lh_done3
.Lh_aligned:
    /* Spread color byte into all 4 bytes of d0.l */
    move.b  %d0, %d1
    lsl.w   #8, %d0
    or.b    %d1, %d0
    move.w  %d0, %d1
    swap    %d0
    move.w  %d1, %d0

    /* Fill 4-pixel longwords while >= 4 bytes remain (d2 >= 3) */
    move.w  %d2, %d1
    addq.w  #1, %d1             /* total remaining                       */
    lsr.w   #2, %d1
    beq.s   .Lh_tail
    subq.w  #1, %d1
.Lh_long:
    move.l  %d0, (%a0)+
    dbf     %d1, .Lh_long
.Lh_tail:
    addq.w  #1, %d2
    andi.w  #3, %d2
    beq.s   .Lh_done3
    subq.w  #1, %d2
.Lh_byte:
    move.b  %d0, (%a0)+
    dbf     %d2, .Lh_byte
.Lh_done3:
    move.l  (%sp)+, %d3
.Lh_done:
    move.l  (%sp)+, %d2
    rts

/*
 * void fx_md_c2t_row_asm(const uint8_t *src8, uint32_t *dst_tile_row)
 * Packs 8 chunky 4-bit pixels (src8[0..7]) into one big-endian 32-bit
 * Mega Drive VDP 4bpp tile row (0xP0P1P2P3P4P5P6P7) for direct DMA.
 */
    .globl  fx_md_c2t_row_asm
fx_md_c2t_row_asm:
    movea.l 4(%sp), %a0         /* src8                                  */
    movea.l 8(%sp), %a1         /* dst_tile_row                          */
    move.b  (%a0)+, %d0
    andi.w  #0x0F, %d0
    lsl.b   #4, %d0
    move.b  (%a0)+, %d1
    andi.b  #0x0F, %d1
    or.b    %d1, %d0
    move.b  %d0, (%a1)+

    move.b  (%a0)+, %d0
    lsl.b   #4, %d0
    move.b  (%a0)+, %d1
    andi.b  #0x0F, %d1
    or.b    %d1, %d0
    move.b  %d0, (%a1)+

    move.b  (%a0)+, %d0
    lsl.b   #4, %d0
    move.b  (%a0)+, %d1
    andi.b  #0x0F, %d1
    or.b    %d1, %d0
    move.b  %d0, (%a1)+

    move.b  (%a0)+, %d0
    lsl.b   #4, %d0
    move.b  (%a0)+, %d1
    andi.b  #0x0F, %d1
    or.b    %d1, %d0
    move.b  %d0, (%a1)+
    rts
