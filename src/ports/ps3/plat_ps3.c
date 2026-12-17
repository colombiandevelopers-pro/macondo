/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PlayStation 3 (Cell PPU) Phase 3 PoC runtime stub for ps3dev / PSL1GHT. */
#include <stdint.h>

volatile uint32_t maco_ps3_poc_magic = 0x53434500u; /* "SCE\0" */

int main(void) {
    /*
     * Full RSX/GL, audio and pad integration requires ps3dev/PSL1GHT and
     * legal PS3UPDAT.PUP system firmware in RPCS3.
     */
    maco_ps3_poc_magic = 0x4D41434Fu; /* "MACO" */
    return 0;
}
