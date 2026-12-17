/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Minimal ARMv3 (ARM60) big-endian startup for 3DO AIF executable. */
    .syntax unified
    .arch armv3
    .section .text.startup, "ax"
    .global _start
_start:
    /* Preserve Portfolio OS entry context and call C PoC entry. */
    stmfd   sp!, {r4-r12, lr}
    bl      maco_3do_main
    ldmfd   sp!, {r4-r12, lr}
    mov     pc, lr
