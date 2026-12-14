/* Move calico's IRQ and SVC stacks out of the tiny DTCM reserved area into
 * main RAM.  The stock ds9-legacy linker script gives the IRQ stack 256 bytes
 * and the SVC stack only 64 bytes, and the SVC stack grows down into the IRQ
 * stack; a BIOS call or a PXI/DLDI handler deeper than that corrupts the
 * interrupt stack.  These strong definitions override the linker script's
 * PROVIDE_HIDDEN values.  GPL-2.0. */

    .section .bss
    .align 3
    .global maco_irq_stack
maco_irq_stack:
    .space 4096
    .global maco_svc_stack
maco_svc_stack:
    .space 4096

    .global __sp_irq
    .global __sp_svc
    .set __sp_irq, maco_irq_stack + 4096
    .set __sp_svc, maco_svc_stack + 4096
