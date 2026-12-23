/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* GP32 GXB entry (loaded at 0x0C000000 by the BIOS Free Launcher or by the
 * open boot ROM tools/gp32 boot stub). Header layout follows the GP32 SDK
 * crt0 (branch to 0x40, image base, section bounds, 0x44450011 tags).
 * The entry switches to SVC with interrupts off, sets the IRQ and SVC
 * stacks at the top of the 8 MiB SDRAM, clears BSS and calls maco_run.
 * gp32_irq_entry is the IRQ handler the open boot ROM vectors to. GPL-2.0. */
    .section .text.start, "ax"
    .arm
    .global _start
_start:
    b       reset
    .word   0x0C000000
    .word   __data_end
    .word   __data_end
    .word   __bss_start
    .word   __bss_end
    .word   0
    .word   0x44450011
    .word   0x44450011
    .word   0, 0, 0, 0, 0, 0, 0
reset:
    mrs     r0, cpsr
    bic     r0, r0, #0x1F
    orr     r1, r0, #0xD2           /* IRQ mode, IRQ/FIQ masked */
    msr     cpsr_c, r1
    ldr     sp, =0x0C7FC000
    orr     r1, r0, #0xD3           /* SVC mode, IRQ/FIQ masked */
    msr     cpsr_c, r1
    ldr     sp, =0x0C7F8000
    ldr     r0, =__bss_start
    ldr     r1, =__bss_end
    mov     r2, #0
1:  cmp     r0, r1
    strlo   r2, [r0], #4
    blo     1b
    bl      maco_run
2:  b       2b

    .global gp32_irq_entry
gp32_irq_entry:
    sub     lr, lr, #4
    stmfd   sp!, {r0-r3, r12, lr}
    bl      gp32_irq
    ldmfd   sp!, {r0-r3, r12, pc}^

    .global gp32_enable_irq
gp32_enable_irq:
    mrs     r0, cpsr
    bic     r0, r0, #0x80
    msr     cpsr_c, r0
    bx      lr
    .ltorg
