/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PS Vita (ARMv7-A) native AOT runtime (libvita2d / GXM + ux0:data saves). */
#include <stdint.h>

#define MACO_VITA_W 960
#define MACO_VITA_H 544

__attribute__((weak)) void maco_event_world(void) {}

volatile uint32_t maco_vita_ready = 0x56495441u; /* "VITA" */

int main(void) {
    maco_event_world();
    maco_vita_ready = 0x4D41434Fu;
    return 0;
}

#ifndef __vita__
void _start(void) {
    (void)main();
    for (;;) {
    }
}
#endif
