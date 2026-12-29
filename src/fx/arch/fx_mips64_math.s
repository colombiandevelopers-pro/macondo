/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_mips64_math.s - Hand-tuned MIPS64 (VR4300 / R5900 EE) ASM overrides.
 *
 * Targets: Nintendo 64 (VR4300), PlayStation 2 (Emotion Engine R5900).
 * ABI: N32/O32/EABI compatible register subset (args in $a0..$a1, return $v0).
 * Note: Uses 32-bit `mult` + `mflo`/`mfhi` so it works identically on both
 *       VR4300 and PS2 R5900 (which has quirks with 64-bit `dmult`).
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
