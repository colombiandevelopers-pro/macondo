/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original minimal IPL3 for emulator-only flat ROMs. GPL-2.0.
 * For experiments with older emulator boot paths: skip RDRAM training and
 * load the program by PI DMA directly into emulator-provided memory.
 * This bootstrap is NOT suitable for physical hardware or flash cartridges. */
    .set noreorder
    .section .text,"ax"
    .globl _emu_ipl3
_emu_ipl3:
    lui $t0,0xa460
1:  lw $t1,0x10($t0)
    andi $t1,$t1,3
    bnez $t1,1b
    nop
    li $t1,0x400
    sw $t1,0($t0)
    lui $t1,0x1000
    ori $t1,$t1,0x1000
    sw $t1,4($t0)
    lui $t1,0xb000
    lw $t2,0x10($t1)
    addiu $t2,$t2,-1
    sw $t2,0x0c($t0)
2:  lw $t1,0x10($t0)
    andi $t1,$t1,3
    bnez $t1,2b
    nop
    lui $t0,0xa404
    lui $t1,0x00aa
    ori $t1,$t1,0xaa0e
    sw $t1,0x10($t0)
    sw $zero,0x1c($t0)
    lui $t0,0xa408
    sw $zero,0($t0)
    lui $t0,0xa430
    li $t1,0x555
    sw $t1,0x0c($t0)
    li $t1,0x800
    sw $t1,0($t0)
    lui $t0,0xa460
    li $t1,2
    sw $t1,0x10($t0)
    lui $t0,0xa480
    sw $zero,0x18($t0)
    lui $t0,0xa450
    sw $zero,0x0c($t0)
    lui $t0,0xa000
    lui $t1,0x0040
    sw $t1,0x318($t0)
    li $t1,1
    sw $t1,0x300($t0)
    lui $sp,0x8040
    addiu $sp,$sp,-16
    lui $t0,0x8000
    ori $t0,$t0,0x400
    jr $t0
    nop
