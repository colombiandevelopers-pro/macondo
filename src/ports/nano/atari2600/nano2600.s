; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Atari 2600 top-level source.
        .setcpu "6502"
        .include "nano2600.inc"
        .include "nano2600_kernel.s"
        .include "nano2600_vm.s"
        .include "nano_data.s"

        .segment "VECTORS"
        .word   start, start, start
