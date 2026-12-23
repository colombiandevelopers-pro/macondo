/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Open GP32 boot ROM (replaces the firmware for emulator validation):
 * exception vectors, minimal clock setup (MPLL 100 MHz, HCLK 50, PCLK 25),
 * a copy of the GXB appended at offset 0x100 to 0x0C000000, the
 * "MACO" mailbox telling the game that IRQs vector to gp32_irq_entry
 * through 0x0C7FFF00, and a jump to the GXB entry. GPL-2.0. */
    .section .text, "ax"
    .arm
    .global _start
_start:
    b       boot                    /* reset */
    b       .                       /* undefined */
    b       .                       /* SWI */
    b       .                       /* prefetch abort */
    b       .                       /* data abort */
    b       .
    ldr     pc, irq_slot            /* IRQ -> RAM trampoline */
    b       .                       /* FIQ */
irq_slot:
    .word   0x0C7FFF00
boot:
    mrs     r0, cpsr
    bic     r0, r0, #0x1F
    orr     r0, r0, #0xD3
    msr     cpsr_c, r0
    ldr     r0, =0x14800000         /* clock & power */
    ldr     r1, =((0x5C << 12) | (4 << 4) | 1)
    str     r1, [r0, #4]            /* MPLLCON: 12 MHz * 100 / (6 * 2) = 100 MHz */
    mov     r1, #3
    str     r1, [r0, #0x14]         /* CLKDIVN: HCLK = FCLK/2, PCLK = HCLK/2 */
    /* LZSS: flag byte (LSB first), 1 = match: 16-bit little-endian word,
     * offset = (v & 0xFFF) + 1, length = (v >> 12) + 3; 0 = literal byte. */
    ldr     r0, payload_len
    adr     r1, payload
    ldr     r2, =0x0C000000
    add     r0, r0, r2
lz_block:
    cmp     r2, r0
    bhs     lz_done
    ldrb    r3, [r1], #1
    mov     r4, #8
lz_bit:
    cmp     r2, r0
    bhs     lz_done
    tst     r3, #1
    bne     lz_match
    ldrb    r5, [r1], #1
    strb    r5, [r2], #1
    b       lz_next
lz_match:
    ldrb    r5, [r1], #1
    ldrb    r6, [r1], #1
    orr     r5, r5, r6, lsl #8
    mov     r6, r5, lsr #12
    add     r6, r6, #3
    mov     r5, r5, lsl #20
    mov     r5, r5, lsr #20
    add     r5, r5, #1
    sub     r5, r2, r5
lz_copy:
    ldrb    r7, [r5], #1
    strb    r7, [r2], #1
    subs    r6, r6, #1
    bne     lz_copy
lz_next:
    mov     r3, r3, lsr #1
    subs    r4, r4, #1
    bne     lz_bit
    b       lz_block
lz_done:
    ldr     r0, =0x0C7FFF10
    ldr     r1, =0x4F43414D         /* 'MACO' */
    str     r1, [r0]
    ldr     pc, =0x0C000000
    .ltorg
    .org    0xF8
payload_len:
    .word   0
    .word   0
payload:
