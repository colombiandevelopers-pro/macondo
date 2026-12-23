@ Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
@
@ Sony PocketStation start-up code and the kernel IRQ callback.
@
@ The BIOS maps the whole memory-card file at 0x02000000 and calls the entry
@ point stored at title-sector offset 0x5C (here the first word after the file
@ header, 0x02000280) in ARM state and User mode with r0 = launch parameter.
@ User RAM is 0x200..0x7FF; the stack grows down from 0x800.
@
@ FLASH CANNOT BE READ IN 8-BIT UNITS: every table the platform layer reads is
@ fetched with LDR/LDRH. This start-up code copies .data with word loads.

        .arm
        .section .text.start, "ax", %progbits
        .global _start
_start:
        ldr     sp, =0x800
        ldr     r1, =__data_load
        ldr     r2, =__data_start
        ldr     r3, =__data_end
1:      cmp     r2, r3
        ldrcc   r4, [r1], #4
        strcc   r4, [r2], #4
        bcc     1b
        ldr     r2, =__bss_start
        ldr     r3, =__bss_end
        mov     r4, #0
2:      cmp     r2, r3
        strcc   r4, [r2], #4
        bcc     2b
        ldr     r1, =main
        bx      r1

@ IRQ callback installed with SWI 01h (SetCallbacks(1, proc)). The kernel IRQ
@ handler has already saved r0, r1 and r12; r2 and r3 are ours to preserve.
@ Timer 0 (INT bit 7) is the frame tick; Timer 1 (INT bit 8) toggles the DAC
@ square wave. INT_LATCH = 0x0A000000, INT_ACK = 0x0A000010.
        .section .text.pks_irq, "ax", %progbits
        .global pks_irq_callback
        .type   pks_irq_callback, %function
pks_irq_callback:
        stmfd   sp!, {r2, r3}
        ldr     r0, =0x0A000000
        ldr     r1, [r0]
        tst     r1, #0x80
        beq     3f
        mov     r2, #0x80
        str     r2, [r0, #0x10]
        ldr     r3, =pks_ticks
        ldr     r2, [r3]
        add     r2, r2, #1
        str     r2, [r3]
3:      tst     r1, #0x100
        beq     4f
        mov     r2, #0x100
        str     r2, [r0, #0x10]
        ldr     r3, =pks_dac            @ {int32 level, int32 amplitude}
        ldr     r2, [r3]
        rsb     r2, r2, #0              @ flip the square wave
        cmp     r2, #0
        ldreq   r2, [r3, #4]            @ first edge after a note start
        str     r2, [r3]
        ldr     r3, =0x0D800014         @ DAC_DATA: signed level in bits 8..15
        mov     r2, r2, lsl #8
        str     r2, [r3]
4:      ldmfd   sp!, {r2, r3}
        bx      lr
        .ltorg

        .end
