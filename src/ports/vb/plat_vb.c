/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Virtual Boy (NEC V810) native AOT runtime template (384x224 stereo red). */
#include <stdint.h>

volatile uint16_t *const VB_VIP_DPCTRL = (volatile uint16_t *)0x0005F822u;
volatile uint16_t *const VB_VIP_BKCOL  = (volatile uint16_t *)0x0005F870u;

int main(void) {
    *VB_VIP_BKCOL = 0x0003u; /* Bright red */
    *VB_VIP_DPCTRL = 0x0303u;
    for (;;) {
    }
    return 0;
}
