/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Freestanding Sega CD payload startup: runs from Word RAM at 0x200000. */
    .section .text.boot,"ax"
    .globl _start
_start:
    move.w #0x2700,%sr
    movea.l #0xFFFD00,%a7
    moveq #0,%d0
    lea __bss_start,%a0
    lea __bss_end,%a1
1:
    cmpa.l %a1,%a0
    bcc 2f
    move.b %d0,(%a0)+
    bra 1b
2:
    jsr segacd_entry
3:
    bra 3b
