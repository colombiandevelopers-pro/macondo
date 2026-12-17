/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original Macondo Neo Geo CD startup. GPL-2.0.
 * The PRG is loaded by the Neo Geo CD BIOS into RAM at 0, so the vector
 * table, CD header, code and initialised data image all live in the loaded
 * PRG while .bss sits in the BIOS work RAM region below the stack. */
#include "game_console_save.h"
    .section .text.boot,"ax"
    .globl _start
_start:
    .long 0x10f300,0xc00402
    .long 0xc00408,0xc0040e,0xc00414,0xc00426
    .long 0xc00426,0xc00426,0xc0041a,0xc00420,0xc00426,0xc00426
    .long 0xc00426,0xc00426,0xc00426,0xc0042c
    /* CD BIOS extra vectors. */
    .long 0xc00522,0xc00528,0xc0052e,0xc00534,0xc0053a
    .long 0xc004f2,0xc004ec,0xc004e6,0xc004e0
    /* CD systems swap the VBlank/HBlank vector numbers: VBlank is at 0x68. */
    .long neogeo_timer,neogeo_vblank,neogeo_timer
    .org 0x100
    .ascii "NEO-GEO\0"
    .word MACONDO_SAVE_NGH
    .long 0x00080000
    .long 0x00108000
    .word 0
    .byte 2,0
    .long neogeo_dips,neogeo_dips,neogeo_dips
    jmp neogeo_user
    jmp neogeo_player_start
    jmp neogeo_demo_end
    jmp neogeo_coin_sound
    .word 0xf800
    .word 0xffff
    .fill 17,4,0xffffffff
    .org 0x182
    .long neogeo_recognition
/* Required word-for-word BIOS recognition constant (public hardware docs). */
neogeo_recognition:
    .word 0x7600,0x4a6d,0x0a14,0x6600,0x003c,0x206d,0x0a04,0x3e2d
    .word 0x0a08,0x13c0,0x0030,0x0001,0x3210,0x0c01,0x00ff,0x671a
    .word 0x3028,0x0002,0xb02d,0x0ace,0x6610,0x3028,0x0004,0xb02d
    .word 0x0acf,0x6606,0xb22d,0x0ad0,0x6708,0x5088,0x51cf,0xffd4
    .word 0x3607,0x4e75,0x206d,0x0a04,0x3e2d,0x0a08,0x3210,0xe049
    .word 0x0c01,0x00ff,0x671a,0x3010,0xb02d,0x0ace,0x6612,0x3028
    .word 0x0002,0xe048,0xb02d,0x0acf,0x6606,0xb22d,0x0ad0,0x6708
    .word 0x5888,0x51cf,0xffd8,0x3607,0x4e75
neogeo_dips:
    .ascii MACONDO_GAME_TITLE
    .byte 0xff,0xff,0xff,0xff,0xff,0xff
    .fill 10,1,0

    .section .text,"ax"
neogeo_user:
    move.b %d0,0x300001
    /* Requests 0/1 hand control back to the CD BIOS; 2/3 enter the game. */
    cmpi.b #2,0x10fdae
    bcs 4f
    cmpi.b #3,0x10fdae
    bhi 4f
    move.w #0x2700,%sr
    move.w #7,0x3c000c
    lea __data_start,%a0
    lea __data_start_in_ram,%a1
    move.l #__data_end,%d0
    subi.l #__data_start,%d0
    beq 2f
1:  move.b (%a0)+,(%a1)+
    subq.l #1,%d0
    bne 1b
2:  lea __bss_start,%a0
    lea __bss_end,%a1
3:  cmpa.l %a1,%a0
    bcc 5f
    clr.b (%a0)+
    move.b %d0,0x300001
    bra 3b
5:  move.b #1,0x3a001b
    move.w #0x2000,%sr
    jsr main
    rts
4:  jmp 0xc00444
neogeo_player_start:
    move.b #1,0x10fdb4
    rts
neogeo_demo_end:
    rts
neogeo_coin_sound:
    rts
neogeo_vblank:
    btst #7,0x10fd80
    beq 6f
    movem.l %d0-%d7/%a0-%a6,-(%sp)
    move.w #4,0x3c000c
    move.b %d0,0x300001
    movea.l #0x10f300,%a5
#ifndef MACONDO_NATIVE_AOT
    jsr 0xc0044a
#endif
    jsr rom_callback_VBlank
    movem.l (%sp)+,%d0-%d7/%a0-%a6
    rte
6:  jmp 0xc00438
neogeo_timer:
    move.w #2,0x3c000c
    move.b %d0,0x300001
    rte

    .globl neogeo_card_call
neogeo_card_call:
    movem.l %d2-%d7/%a2-%a6,-(%sp)
    move.w %sr,-(%sp)
    ori.w #0x700,%sr
    movea.l #0x10f300,%a5
    jsr 0xc00468
    move.w (%sp)+,%sr
    movem.l (%sp)+,%d2-%d7/%a2-%a6
    rts
