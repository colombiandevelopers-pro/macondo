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

/* Position-independent Mega-CD H-Int line-doubler copied to Work RAM 0xFF2040.
 * Mirrors tools/make_genesis_ssf_mode7.py m7_hint_asm identically using Work RAM
 * state (0xFF2038.w = vs_cur, 0xFF203A.b = armed) so it never touches Word RAM. */
    .globl scd_hint_code_start
    .globl scd_hint_code_end
    .align 2
scd_hint_code_start:
    move.l %d0, -(%sp)
    move.b 0xC00008, %d0
    cmpi.b #79, %d0
    bcc.s .Lscd_floor
    cmpi.b #32, %d0
    bcs.s .Lscd_done
    move.w #0x8A00, 0xC00004
    move.l (%sp)+, %d0
    rte
.Lscd_floor:
    cmpi.b #223, %d0
    bcc.s .Lscd_done
    cmpi.b #222, %d0
    bne.s .Lscd_no_rst
    move.w #0x8A26, 0xC00004
.Lscd_no_rst:
    tst.b 0xFF203A
    bne.s .Lscd_run
    move.b #1, 0xFF203A
    move.l #0x40000010, 0xC00004
    move.w 0xFF2038, 0xC00000
    move.l (%sp)+, %d0
    rte
.Lscd_run:
    btst #0, %d0
    bne.s .Lscd_done
    subq.w #1, 0xFF2038
    move.l #0x40000010, 0xC00004
    move.w 0xFF2038, 0xC00000
.Lscd_done:
    move.l (%sp)+, %d0
    rte
scd_hint_code_end:

/* Position-independent Mega-CD Level-6 V-Int handler copied to Work RAM 0xFF20E0.
 * Runs EVERY 60 Hz VBlank (even while Sub-CPU owns Word RAM) so VSRAM, R10 and
 * H-Int state NEVER drift or flicker across multi-VBlank frames. */
    .globl scd_vint_code_start
    .globl scd_vint_code_end
    .align 2
scd_vint_code_start:
    clr.b 0xFF203A
    clr.w 0xFF2038
    move.l #0x40000010, 0xC00004
    move.w #0, 0xC00000
    move.w #0x8A26, 0xC00004
    rte
scd_vint_code_end:
