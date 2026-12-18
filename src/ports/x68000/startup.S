/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sharp X68000 freestanding payload startup loaded at 0x00010000 by boot.asm. */
    .section .text.start,"ax"
    .globl _start
_start:
    movea.l #0x000F0000,%sp
    moveq #0,%d0
    lea __bss_start,%a0
    lea __bss_end,%a1
1:
    cmpa.l %a1,%a0
    bcc.s 2f
    move.b %d0,(%a0)+
    bra.s 1b
2:
    jsr maco_run
3:
    bra.s 3b
