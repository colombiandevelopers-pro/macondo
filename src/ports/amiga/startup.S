/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Amiga freestanding payload startup loaded at 0x00010000 by boot.asm.
 * The bootblock executes in user mode, so no privileged SR writes are used;
 * the payload installs its own user stack, clears BSS and enters maco_run. */
    .section .text.start,"ax"
    .globl _start
_start:
    movea.l #0x0007F000,%sp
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
