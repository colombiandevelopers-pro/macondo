/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_mips32_math.s - Hand-tuned MIPS32 (R3000A / Allegrex) ASM overrides.
 *
 * Targets: PlayStation 1 (R3000A), PlayStation Portable (Allegrex).
 * ABI: O32 (no leading underscore; args in $a0..$a3, return in $v0).
 * Exports expected from backend: g_fx_mips_fb, g_fx_mips_w, g_fx_mips_h.
 */

    .text
    .set    noreorder
    .align  2

/* fx16_t fx_mul88_asm(fx16_t a [$a0], fx16_t b [$a1]) */
    .globl  fx_mul88_asm
    .ent    fx_mul88_asm
fx_mul88_asm:
    mult    $a0, $a1
    mflo    $v0
    jr      $ra
    sra     $v0, $v0, 8
    .end    fx_mul88_asm

/* fx32_t fx_mul1616_asm(fx32_t a [$a0], fx32_t b [$a1]) */
    .globl  fx_mul1616_asm
    .ent    fx_mul1616_asm
fx_mul1616_asm:
    mult    $a0, $a1
    mflo    $t0
    mfhi    $t1
    srl     $t0, $t0, 16
    sll     $t1, $t1, 16
    jr      $ra
    or      $v0, $t0, $t1
    .end    fx_mul1616_asm

/* int16_t fx_project_z_asm(int16_t val [$a0], uint8_t z_idx [$a1]) */
    .globl  fx_project_z_asm
    .ent    fx_project_z_asm
fx_project_z_asm:
    andi    $a1, $a1, 0xFF
    sll     $a1, $a1, 1
    la      $t0, fx_inv_z_lut
    addu    $t0, $t0, $a1
    lhu     $t1, 0($t0)
    mult    $a0, $t1
    mflo    $v0
    jr      $ra
    sra     $v0, $v0, 8
    .end    fx_project_z_asm

/*
 * void fx_hal_fb_draw_hline_solid(int16_t y [$a0], int16_t xl [$a1],
 *                                 int16_t xr [$a2], uint8_t color [$a3])
 */
    .globl  fx_hal_fb_draw_hline_solid
    .ent    fx_hal_fb_draw_hline_solid
fx_hal_fb_draw_hline_solid:
    bltz    $a0, .L_m32_done
    nop
    la      $t0, g_fx_mips_h
    lhu     $t0, 0($t0)
    slt     $t1, $a0, $t0
    beqz    $t1, .L_m32_done
    nop

    slt     $t1, $a2, $a1
    beqz    $t1, .L_m32_noswap
    nop
    move    $t1, $a1
    move    $a1, $a2
    move    $a2, $t1
.L_m32_noswap:
    bgez    $a1, .L_m32_xl_ok
    nop
    move    $a1, $zero
.L_m32_xl_ok:
    la      $t0, g_fx_mips_w
    lhu     $t0, 0($t0)
    addiu   $t2, $t0, -1
    slt     $t1, $t2, $a2
    beqz    $t1, .L_m32_xr_ok
    nop
    move    $a2, $t2
.L_m32_xr_ok:
    slt     $t1, $a2, $a1
    bnez    $t1, .L_m32_done
    nop

    la      $t3, g_fx_mips_fb
    lw      $t3, 0($t3)
    beqz    $t3, .L_m32_done
    nop
    multu   $a0, $t0
    mflo    $t4
    addu    $t3, $t3, $t4
    addu    $t3, $t3, $a1       /* dst = fb + y * w + xl */
    subu    $t4, $a2, $a1
    addiu   $t4, $t4, 1         /* len = xr - xl + 1     */

    andi    $a3, $a3, 0xFF
    sll     $t5, $a3, 8
    or      $a3, $a3, $t5
    sll     $t5, $a3, 16
    or      $a3, $a3, $t5       /* 4-pixel word          */

    sltiu   $t1, $t4, 8
    bnez    $t1, .L_m32_bytes
    nop
.L_m32_align:
    andi    $t1, $t3, 3
    beqz    $t1, .L_m32_words
    nop
    sb      $a3, 0($t3)
    addiu   $t3, $t3, 1
    addiu   $t4, $t4, -1
    bgtz    $t4, .L_m32_align
    nop
    b       .L_m32_done
    nop
.L_m32_words:
    sltiu   $t1, $t4, 4
    bnez    $t1, .L_m32_bytes
    nop
    sw      $a3, 0($t3)
    addiu   $t3, $t3, 4
    addiu   $t4, $t4, -4
    b       .L_m32_words
    nop
.L_m32_bytes:
    beqz    $t4, .L_m32_done
    nop
    sb      $a3, 0($t3)
    addiu   $t3, $t3, 1
    b       .L_m32_bytes
    addiu   $t4, $t4, -1
.L_m32_done:
    jr      $ra
    nop
    .end    fx_hal_fb_draw_hline_solid
