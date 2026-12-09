/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original Macondo AES/MVS runtime. GPL-2.0.
 * Register/header layout and fixed cartridge-recognition words are documented
 * at https://wiki.neogeodev.org/ (public-domain hardware documentation).
 * No ngdevkit runtime or other LGPL-3 code is linked into this cartridge.
 */
#include "game_console_save.h"
    .section .text.boot,"ax"
    .globl _start
_start:
    .long 0x10f300,0xc00402
    .long 0xc00408,0xc0040e,0xc00414,0xc0041a
    .long 0xc0041a,0xc0041a,0xc0041a,0xc00420,0xc00426,0xc00426
    .org 0x64
    .long neogeo_vblank,neogeo_timer
    .org 0x100
    .ascii "NEO-GEO\0"
    .word MACONDO_SAVE_NGH
    .long 0x100000,__neogeo_backup_start
    .word 512
    .byte 2,0
    .long neogeo_dips,neogeo_dips,neogeo_dips
    jmp neogeo_user
    jmp neogeo_player_start
    rts
    .space 4
    rts
    .space 4
    .org 0x182
    .long neogeo_recognition
/* Required word-for-word BIOS recognition constant, not an external CRT.
 * https://wiki.neogeodev.org/index.php/Security_code */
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
    /* BIOS requests 0 (MVS init) and 1 (logo) must return promptly.
     * Requests 2/3 enter the game. Never use C globals before CRT init. */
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
4:  /* Requests 0/1 are BIOS init/logo callbacks: return to the BIOS so it can
     * continue booting into request 2/3. Jumping to SYSTEM_RETURN here made
     * the console fall back to the hardware test menu. */
    rts
neogeo_player_start:
    move.b #1,0x10fdb4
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
