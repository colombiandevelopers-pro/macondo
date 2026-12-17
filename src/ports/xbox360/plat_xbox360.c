/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Xbox 360 (Xenon PowerPC64) Phase 4 PoC runtime stub for xsdk / libxenon. */
#include <stdint.h>

volatile uint32_t maco_xbox360_poc_magic = 0x58455832u; /* "XEX2" */

int main(void) {
    /*
     * Retail XEX2 execution requires RGH/JTAG on physical hardware or
     * xsdk (powerpc-xsdk-elf) / libxenon; Xenia homebrew support is limited.
     */
    maco_xbox360_poc_magic = 0x4D41434Fu; /* "MACO" */
    return 0;
}
