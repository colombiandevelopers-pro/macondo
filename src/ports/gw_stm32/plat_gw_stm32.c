/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Game & Watch 2020/2021 STM32H7B0 (ARM Cortex-M7) "BIOS nano" + AOT runtime.
 * Note: Strictly for STM32H7B0 re-releases; zero original SM5xx code. */
#include <stdint.h>

#define MACO_GW_W 320
#define MACO_GW_H 240

__attribute__((weak)) void maco_event_world(void) {}

static uint16_t gw_tft_fb[MACO_GW_W * MACO_GW_H];

int maco_gw_stm32_main(void) {
    maco_event_world();
    gw_tft_fb[0] = 0x07E0u;
    return 0;
}

void _start(void) {
    (void)maco_gw_stm32_main();
    for (;;) {
    }
}
