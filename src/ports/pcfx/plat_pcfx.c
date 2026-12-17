/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PC-FX (NEC V810) Phase 5 PoC runtime stub for v810-gcc / liberis. */
#include <stdint.h>

/*
 * When v810-gcc + liberis are installed in .toolchain/v810, this file is
 * compiled to a V810 ELF and packed into a bootable PC-FX CUE/BIN image.
 * Without v810-gcc, tools/build_phase5_ports.py emits a minimal V810 PoC
 * machine-code payload directly into the bootable PC-FX CD image.
 */
volatile uint32_t maco_pcfx_poc_magic = 0x50434658u; /* "PCFX" */

int main(void) {
    maco_pcfx_poc_magic = 0x4D41434Fu; /* "MACO" */
    for (;;) {
        __asm__ volatile ("nop");
    }
    return 0;
}
