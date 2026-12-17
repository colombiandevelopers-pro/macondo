/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Nokia N-Gage (ARMv4T Symbian 6.1 / EKA1) native AOT runtime. */
#include <stdint.h>

#define MACO_NGAGE_W 176
#define MACO_NGAGE_H 208

__attribute__((weak)) void maco_event_world(void) {}

static uint16_t ngage_fb[MACO_NGAGE_W * MACO_NGAGE_H];

int maco_ngage_main(void) {
    maco_event_world();
    ngage_fb[0] = 0x07E0u;
    return 0;
}

void _start(void) {
    (void)maco_ngage_main();
    for (;;) {
    }
}
