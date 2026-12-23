/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Bandai Pippin game image header and PowerPC entry.
 *
 * The image is linked at 0 (src/ports/pippin/link.ld) and loaded by the boot
 * blocks of tools/pippin/boot.S, which add the load address to every word in
 * the relocation table (tools/pippin/elfimage.py), clear the bss and call the
 * transition vector below through Mixed Mode with r3 = PippinBootInfo *.
 * No Mac OS code is involved: the ROM's 68k emulator runs the boot blocks,
 * and its interrupt handlers keep the tick count and the ADB bus going.
 *
 * Header (image offset 0):
 *   0  transition vector: entry address (relocated), TOC (unused, 0)
 *   8  'MACO'
 *  12  address of the AppleJack pad state (relocated; written by the boot
 *      code's ADB service routine)
 *
 * The entry makes the freshly loaded code visible to instruction fetch
 * (dcbst + icbi over the initialised image, 32-byte lines on the 603), then
 * runs the game on the stack Mixed Mode handed over. It never returns.
 * GPL-2.0. */
    .section .text.start, "ax"
    .align 2
    .global __maco_header
__maco_header:
    .long   __maco_entry
    .long   0
    .ascii  "MACO"
    .long   maco_pippin_pad

    .global __maco_entry
__maco_entry:
    mr      r31, r3
    bcl     20, 31, 1f
1:  mflr    r12
    addi    r4, r12, __maco_header - 1b         /* image base */
    addis   r5, r12, (__data_end - 1b)@ha       /* end of the initialised image */
    addi    r5, r5, (__data_end - 1b)@l
    mr      r6, r4
2:  dcbst   0, r6
    addi    r6, r6, 32
    cmplw   r6, r5
    blt     2b
    sync
    mr      r6, r4
3:  icbi    0, r6
    addi    r6, r6, 32
    cmplw   r6, r5
    blt     3b
    sync
    isync
    stwu    r1, -64(r1)
    li      r0, 0
    stw     r0, 0(r1)                           /* end of the frame chain */
    mr      r3, r31
    bl      maco_pippin_main
4:  b       4b
