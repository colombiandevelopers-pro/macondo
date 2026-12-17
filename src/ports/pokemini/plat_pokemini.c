/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Pokemon Mini (S1C88) Phase 3 PoC runtime stub for c88-pokemini / libpm. */
#include <stdint.h>

volatile uint8_t maco_pm_poc_magic = 0x50; /* 'P' */

int main(void) {
    /*
     * When c88-pokemini is configured, compile against libpm; otherwise
     * tools/build_phase3_ports.py emits a valid S1C88 .min cartridge ROM.
     */
    volatile uint8_t *prc_fb = (volatile uint8_t *)0x1000;
    for (uint16_t i = 0; i < 96 * 8; i++) {
        prc_fb[i] = (uint8_t)((i & 1) ? 0xAA : 0x55);
    }
    for (;;) {
    }
    return 0;
}
