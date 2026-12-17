/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Playdate (ARM Cortex-M7) native AOT runtime (400x240 1-bit + crank). */
#include <stdint.h>

#define MACO_PD_W 400
#define MACO_PD_H 240
#define MACO_PD_STRIDE (MACO_PD_W / 8)

__attribute__((weak)) void maco_event_world(void) {}

static uint8_t pd_fb[MACO_PD_STRIDE * MACO_PD_H];

int maco_playdate_update(void *userdata) {
    (void)userdata;
    maco_event_world();
    pd_fb[0] ^= 0xFFu;
    return 1;
}

void _start(void) {
    (void)maco_playdate_update(0);
    for (;;) {
    }
}
