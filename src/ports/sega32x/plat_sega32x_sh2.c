/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Sega 32X dual SH-2 big-endian C PoC compiled with sh2eb-elf-gcc. */
#include <stdint.h>

#define MARS_SYS_BASE 0x20004000u
#define MARS_VDP_BASE 0x20004100u

__attribute__((weak)) void maco_event_world(void) {}

void sh2_master_entry(void) {
    volatile uint16_t *vdp_mode = (volatile uint16_t *)(MARS_VDP_BASE + 0x00u);
    maco_event_world();
    *vdp_mode = 0x0001u; /* Packed pixel mode */
    for (;;) {
    }
}
