/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original bridge for libdragon's flat IPL3 loader. GPL-2.0.
 * A flat ROM loads at $80000400; modern libdragon normally loads an additional
 * ELF segment at $80000000 containing interrupt vectors. Restore those vectors,
 * clear BSS and reconstruct the boot flags before entering the SDK CRT. */
    .set noreorder
    .section .boot,"ax"
    .globl macondo_compat_start
macondo_compat_start:
    lui $t0,0xa000
    lw $t1,0x0318($t0)
    bnez $t1,1f
    nop
    lui $t1,0x0080
1:  lui $t2,0xa400
    sw $t1,0($t2)
    lw $t1,0x0300($t0)
    sb $t1,9($t2)
    sb $zero,10($t2)
    sb $zero,11($t2)
    la $t1,maco_intvectors_copy
    li $t2,512
2:  lw $t3,0($t1)
    sw $t3,0($t0)
    addiu $t1,$t1,4
    addiu $t0,$t0,4
    addiu $t2,$t2,-4
    bnez $t2,2b
    nop
    lui $t0,0x8000
    li $t2,512
3:  cache 0x10,0($t0)
    addiu $t0,$t0,32
    addiu $t2,$t2,-32
    bnez $t2,3b
    nop
    la $t0,__bss_start
    la $t1,__bss_end
4:  sltu $t2,$t0,$t1
    beqz $t2,5f
    nop
    sb $zero,0($t0)
    b 4b
    addiu $t0,$t0,1
5:  j _start
    nop
