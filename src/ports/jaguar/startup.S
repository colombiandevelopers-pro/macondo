/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GNU m68k-elf startup for a RAM-loaded Jaguar COFF program. GPL-2.0. */
    .section .text.start,"ax"
    .globl _start
_start:
    move.w #0x2700,%sr
    move.l #0x001ffff0,%sp
    move.l #0x00070007,0x00f0210c
    move.l #0x00070007,0x00f1a10c
    move.l #0,0x00f02114
    move.l #0,0x00f1a114
    move.w #0xffff,0x00f0004e
    lea __bss_start,%a0
    lea __bss_end,%a1
1:  cmpa.l %a1,%a0
    bcc.s 2f
    clr.b (%a0)+
    bra.s 1b
2:  jsr macondo_console_run
3:  bra.s 3b

    .globl jaguar_install_vector
jaguar_install_vector:
    move.l #jaguar_vblank,0x100
    rts

    .globl jaguar_vblank
jaguar_vblank:
    /* GNU m68k C preserves d2-d7/a2-a6 itself. Save only caller-clobbered
       registers here: this ISR also runs at the 8 kHz audio sample rate. */
    movem.l %d0-%d1/%a0-%a1,-(%sp)
    jsr jaguar_interrupt_c
    movem.l (%sp)+,%d0-%d1/%a0-%a1
    rte
