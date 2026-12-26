| Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
|
| Bandai Pippin boot blocks (original code, 68020 assembly for the ROM's 68k
| emulator). The ROM reads the first 1024 bytes of the CD and runs the code
| at bbEntry because bbVersion has the "execute" form (0x44xx). Nothing from
| Mac OS is used: no System file, no Finder, no extensions.
|
| The code
|   1. loads the game image (file "Macondo", contiguous on the HFS volume)
|      with the ROM CD driver (_Read on the boot drive's driver),
|   2. applies its relocation table (32-bit words += load address) and
|      clears its bss,
|   3. switches the AppleJack pad from mouse mode to its own protocol
|      (ADB Listen register 3, handler 0x46) and installs the service routine
|      below, which copies every pad report into the image's pad state,
|   4. calls the image's PowerPC transition vector through Mixed Mode
|      (a routine descriptor, _MixedModeMagic 0xAAFE) with a boot info block.
|
| tools/pippin/make_disc.py fills the parameter block at offset 992.
| Errors fill the screen with one colour: red = bad parameters, green = not
| enough memory, blue = boot drive not found, yellow = CD read error,
| magenta = bad image header. Assemble with --register-prefix-optional.

    .equ    BBVERSION, 0x4418
    .equ    P_MAGIC, 0              | 'MBT1'
    .equ    P_OFFSET, 4             | image byte offset on the CD
    .equ    P_LENGTH, 8             | bytes to read (512 multiple)
    .equ    P_INIT, 12              | initialised image size
    .equ    P_MEMSIZE, 16           | image size including bss
    .equ    P_RELOCS, 20            | relocation table offset in the file
    .equ    P_NRELOCS, 24           | relocation count
    .equ    P_VOFF, 28              | optional video file byte offset on the CD
    .equ    P_VLEN, 32              | optional video file byte length on the CD
    .equ    P_AOFF, 36              | optional ASSETS.DIR byte offset on the CD
    .equ    P_ALEN, 40              | optional ASSETS.DIR byte length on the CD
    | low-memory globals
    .equ    BootDrive, 0x210
    .equ    DrvQHead, 0x30A
    .equ    SysZone, 0x2A6
    .equ    Ticks, 0x16A
    .equ    ScrnBase, 0x824
    | work area (on the stack)
    .equ    W_IOPB, 0               | IOParam, 50 bytes
    .equ    W_DESC, 0               | routine descriptor (after the read)
    .equ    W_INFO, 32              | boot info block handed to the game (40 bytes)
    .equ    W_ADBDB, 80             | ADBDataBlock, 10 bytes
    .equ    W_ADBBUF, 92            | ADB data buffer: length, 2 bytes
    .equ    W_ADBOP, 96             | ADBOpBlock / ADBSetInfoBlock, 12 bytes
    .equ    W_FLAG, 108             | ADBOp completion flag
    .equ    W_SIZE, 128

    .text
    .org 0
    .word   0x4C4B                  | bbID 'LK'
    bra.w   start                   | bbEntry
    .word   BBVERSION
    .word   0                       | bbPageFlags
    .org 122                        | bbSysName..bbScrapName stay empty
    .word   10                      | bbCntFCBs
    .word   20                      | bbCntEvts
    .long   0x4300                  | bb128KSHeap
    .long   0x8000                  | bb256KSHeap
    .long   0x20000                 | bbSysHeapSize

start:
    lea     params(pc),a6
    moveq   #1,d5
    cmpi.l  #0x4D425431,P_MAGIC(a6)
    bne     fatal
    | load address: end of the system heap rounded up to 64 KiB, plus 64 KiB
    movea.l SysZone.w,a0
    move.l  (a0),d7                 | bkLim
    addi.l  #0x1FFFF,d7
    andi.l  #0xFFFF0000,d7
    | the image (file or bss, whichever is larger) plus 256 KiB must stay
    | below the stack
    moveq   #2,d5
    move.l  P_LENGTH(a6),d0
    cmp.l   P_MEMSIZE(a6),d0
    bhs.s   1f
    move.l  P_MEMSIZE(a6),d0
1:  add.l   d7,d0
    addi.l  #0x40000,d0
    cmp.l   sp,d0
    bhi     fatal
    | drive queue element of the boot drive
    moveq   #3,d5
    move.w  BootDrive.w,d6
    movea.l DrvQHead.w,a1
2:  move.l  a1,d0
    beq     fatal
    cmp.w   6(a1),d6                | dQDrive
    beq.s   3f
    movea.l (a1),a1
    bra.s   2b
3:  lea     -W_SIZE(sp),sp
    movea.l sp,a5
    movea.l a5,a0
    moveq   #W_SIZE/4-1,d0
4:  clr.l   (a0)+
    dbra    d0,4b
    | synchronous read of the whole file
    movea.l a5,a0
    move.w  d6,22(a0)               | ioVRefNum = drive number
    move.w  8(a1),24(a0)            | ioRefNum = dQRefNum (driver)
    move.l  d7,32(a0)               | ioBuffer
    move.l  P_LENGTH(a6),36(a0)     | ioReqCount
    move.w  #1,44(a0)               | ioPosMode = fsFromStart
    move.l  P_OFFSET(a6),46(a0)     | ioPosOffset
    .word   0xA002                  | _Read
    moveq   #4,d5
    tst.w   d0
    bne     fatal
    move.w  24(a5),d4               | keep the driver refnum for the game
    | relocate: every listed word gets the load address added
    movea.l d7,a0
    adda.l  P_RELOCS(a6),a0
    move.l  P_NRELOCS(a6),d1
    bra.s   6f
5:  movea.l d7,a1
    adda.l  (a0)+,a1
    add.l   d7,(a1)
6:  subq.l  #1,d1
    bpl.s   5b
    | clear the bss (it overlaps the relocation table just used)
    movea.l d7,a0
    adda.l  P_INIT(a6),a0
    move.l  P_MEMSIZE(a6),d1
    sub.l   P_INIT(a6),d1
    lsr.l   #2,d1
    bra.s   8f
7:  clr.l   (a0)+
8:  subq.l  #1,d1
    bpl.s   7b
    | image header: transition vector, 'MACO', pad state pointer
    moveq   #5,d5
    movea.l d7,a0
    cmpi.l  #0x4D41434F,8(a0)
    bne     fatal
    movea.l 12(a0),a4               | pad state (relocated)
    move.b  #0x80,1(a4)             | mouse byte: button up
    st      2(a4)                   | pad buttons: all up (active low)
    st      3(a4)
    bsr     applejack
    | boot info block for the game
    lea     W_INFO(a5),a0
    move.l  #0x4D424931,(a0)+       | 'MBI1'
    move.l  d7,(a0)+                | load address
    move.l  P_MEMSIZE(a6),(a0)+     | image size with bss
    move.w  d6,(a0)+                | boot drive
    move.w  d4,(a0)+                | CD driver refnum
    move.l  P_OFFSET(a6),(a0)+      | image offset on the CD
    move.l  P_VOFF(a6),(a0)+        | video file offset on the CD
    move.l  P_VLEN(a6),(a0)+        | video file length on the CD
    move.l  P_AOFF(a6),(a0)+        | ASSETS.DIR offset on the CD
    move.l  P_ALEN(a6),(a0)+        | ASSETS.DIR length on the CD
    move.l  sp,d0
    subi.l  #0x40000,d0
    move.l  d0,(a0)+                | heap limit (leaves 256 KiB stack)
    | routine descriptor: one PowerPC routine, C calling convention,
    | one 4-byte stack parameter (procInfo 0xC1)
    movea.l a5,a0
    move.w  #0xAAFE,(a0)            | goMixedModeTrap
    move.w  #0x0700,2(a0)           | version 7, flags 0
    clr.l   4(a0)
    clr.l   8(a0)                   | reserved, selectorInfo, routineCount 0
    move.l  #0xC1,12(a0)            | procInfo
    move.w  #0x0001,16(a0)          | ISA = kPowerPCISA
    clr.w   18(a0)                  | routineFlags
    move.l  d7,20(a0)               | procDescriptor = transition vector
    clr.l   24(a0)
    clr.l   28(a0)
    pea     W_INFO(a5)
    jsr     (a0)
9:  bra.s   9b                      | the game never returns

| Find the AppleJack (original ADB address 3), switch it to handler 0x46 and
| install aj_service with the pad state as its data area. a4 = pad state.
applejack:
    movem.l d4-d7,-(sp)
    .word   0xA077                  | _CountADBs -> d0.w
    move.w  d0,d6
    moveq   #1,d7
10: cmp.w   d6,d7
    bgt     19f
    lea     W_ADBDB(a5),a0
    move.w  d7,d0
    .word   0xA078                  | _GetIndADB -> d0.b address
    cmpi.b  #3,W_ADBDB+1(a5)        | origADBAddr
    beq.s   11f
    addq.w  #1,d7
    bra.s   10b
11: move.b  d0,d5                   | current ADB address
    move.b  d5,5(a4)
    lea     W_ADBBUF(a5),a1
    move.b  #2,(a1)
    move.b  d5,d0
    andi.b  #0x0F,d0
    ori.b   #0x20,d0                | keep the address, service requests on
    move.b  d0,1(a1)
    move.b  #0x46,2(a1)             | AppleJack handler id
    lea     W_ADBOP(a5),a0
    move.l  a1,(a0)                 | dataBuffPtr
    lea     adb_done(pc),a1
    move.l  a1,4(a0)                | opServiceRtPtr
    lea     W_FLAG(a5),a1
    clr.w   (a1)
    move.l  a1,8(a0)                | opDataAreaPtr
    move.b  d5,d0
    lsl.b   #4,d0
    ori.b   #0x0B,d0                | Listen register 3
    .word   0xA07C                  | _ADBOp
    tst.w   d0
    bne.s   13f
    move.l  Ticks.w,d1
    addi.l  #60,d1
12: tst.b   W_FLAG(a5)
    bne.s   13f
    cmp.l   Ticks.w,d1
    bhi.s   12b
13: lea     W_ADBOP(a5),a0
    lea     aj_service(pc),a1
    move.l  a1,(a0)                 | siServiceRtPtr
    move.l  a4,4(a0)                | siDataAreaAddr
    move.b  d5,d0
    .word   0xA07A                  | _SetADBInfo
    tst.w   d0
    bne.s   19f
    move.b  #1,(a4)                 | pad installed
19: movem.l (sp)+,d4-d7
    rts

adb_done:                           | ADBOp completion: a2 = flag
    st      (a2)
    rts

| ADB service routine: a0 = report (length byte, data), a2 = pad state
| (flags, mouse byte, buttons high, buttons low, report count, address).
aj_service:
    move.l  a0,d0
    beq.s   21f
    move.b  (a0)+,d0
    cmpi.b  #2,d0
    blt.s   21f
    move.b  (a0),1(a2)              | bit 7: triggers (active low)
    cmpi.b  #4,d0
    blt.s   20f
    move.b  2(a0),2(a2)             | 16 pad buttons, active low
    move.b  3(a0),3(a2)
20: addq.b  #1,4(a2)
21: rts

| Fill the screen (16 bpp, 640x480) with the colour of error d5 and stop.
fatal:
    lea     colours(pc),a0
    add.w   d5,d5
    move.w  -2(a0,d5.w),d0
    move.w  d0,d1
    swap    d0
    move.w  d1,d0
    movea.l ScrnBase.w,a0
    move.l  #640*480/2-1,d1
22: move.l  d0,(a0)+
    subq.l  #1,d1
    bpl.s   22b
23: bra.s   23b

colours:
    .word   0x7C00, 0x03E0, 0x001F, 0x7FE0, 0x7C1F

    .org 976
params:
    .long   0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .org 1024
