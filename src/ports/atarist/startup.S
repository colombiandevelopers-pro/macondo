/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari ST freestanding payload startup loaded at 0x00010000 by boot.asm. GPL-2.0. */
    .section .text.start,"ax"
    .globl _start
_start:
    move.w #0x2700,%sr
    move.l #0x0007F000,%sp
    moveq #0,%d0
    lea __bss_start,%a0
    lea __bss_end,%a1
1:
    cmpa.l %a1,%a0
    bcc.s 2f
    move.b %d0,(%a0)+
    bra.s 1b
2:
    /* Supervisor mode, interrupts enabled: TOS still provides VBlank/timer. */
    move.w #0x2000,%sr
    jsr maco_run
3:
    bra.s 3b
