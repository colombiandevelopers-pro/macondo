/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Virtual Boy (NEC V810) freestanding startup.
 *
 * The cartridge starts at the reset vector in the last 16 bytes of the
 * power-of-two ROM.  This code initializes .data/.bss in the 64 KiB WRAM,
 * enables the CPU cache, and jumps to main().  The display and sound hardware
 * are initialized by the C backend so the startup stays small and shared.
 */
    .section .text
    .align 1
    .global _start

_start:
    /* Stack pointer lives at the top of WRAM (grows downwards). */
    movhi   hi(0x0500FFC0), r0, sp
    movea  lo(0x0500FFC0), sp, sp

    /* Copy .data from its load address in ROM to its VMA in WRAM. */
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

    /* Zero .bss (the C runtime also initializes its state explicitly). */
    movhi   hi(__bss_start), r0, r6
    movea  lo(__bss_start), r6, r6
    movhi   hi(__bss_end), r0, r7
    movea  lo(__bss_end), r7, r7
    mov     r0, r5
zero_bss:
    cmp     r7, r6
    bge     zero_bss_done
    st.b    r5, 0[r6]
    add     1, r6
    br      zero_bss
zero_bss_done:

    /* Enable the V810 cache (SR24 = 2, matching the standard VB startup). */
    mov     2, r4
    ldsr    r4, sr24

    /* Jump to the C entry point.  lp points at the reset vector address so a
     * return restarts the cartridge instead of running off into RAM. */
    movhi   hi(0x07FFFFF0), r0, lp
    movea  lo(0x07FFFFF0), lp, lp
    movhi   hi(main), r0, r1
    movea  lo(main), r1, r1
    jmp     [r1]

_hang:
    br      _hang

/* --------------------------------------------------------------------- */
/* ROM header, interrupt/reset vectors at the end of the ROM image.      */
    .section .vbvectors, "ax"
    .align 1

    .ascii  "MACONDO VB          "   /* 20-byte title, patched per game */
    .byte   0, 0, 0, 0, 0            /* reserved */
    .ascii  "MC"                     /* maker code */
    .ascii  "MACE"                   /* game code */
    .byte   0                        /* revision */

    /* Hardware interrupt vectors are unused (INTENB remains zero). */
    .fill   0x50, 1, 0

    /* Exception vectors and unused slots up to the reset vector. */
    .fill   0x1A0, 1, 0

    /* Reset vector at 0x07FFFFF0: jump to _start. */
    movhi   hi(_start), r0, r1
    movea  lo(_start), r1, r1
    jmp     [r1]
    .fill   0x06, 1, 0
