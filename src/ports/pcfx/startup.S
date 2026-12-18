/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PC-FX (NEC V810) freestanding startup.  The BIOS loads the payload at
 * 0x00008000 and jumps to its entry point.  Stack lives near the top of the
 * 2 MiB main RAM; the BIOS region 0x7E00-0x7FFF is left untouched. */
    .section .text
    .align 2
    .global _start

_start:
    movhi   hi(0x001FF000), r0, sp
    movea  lo(0x001FF000), sp, sp

    /* Copy initialized .data from its load image. */
    movhi   hi(__data_lma), r0, r4
    movea  lo(__data_lma), r4, r4
    movhi   hi(__data_vma), r0, r6
    movea  lo(__data_vma), r6, r6
    movhi   hi(__data_end), r0, r7
    movea  lo(__data_end), r7, r7
copy_data:
    cmp     r7, r6
    bge     copy_data_done
    ld.b    0[r4], r8
    st.b    r8, 0[r6]
    add     1, r4
    add     1, r6
    br      copy_data
copy_data_done:

    /* Clear .bss. */
    movhi   hi(__bss_start), r0, r6
    movea  lo(__bss_start), r6, r6
    movhi   hi(__bss_end), r0, r7
    movea  lo(__bss_end), r7, r7
    mov     r0, r5
clear_bss:
    cmp     r7, r6
    bge     clear_bss_done
    st.b    r5, 0[r6]
    add     1, r6
    br      clear_bss
clear_bss_done:

    /* Enable the V810 instruction cache (CHCW/SR24 = 2). */
    mov     2, r4
    ldsr    r4, sr24

    movhi   hi(main), r0, r1
    movea  lo(main), r1, r1
    jmp     [r1]

_hang:
    br      _hang
