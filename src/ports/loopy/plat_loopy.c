/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Casio Loopy (SH7021 big-endian) entry point. GPL-2.0. */
#include <stdint.h>
#include "maco_rt.h"

extern uint32_t data_start __asm("__data_start");
extern uint32_t data_end __asm("__data_end");
extern uint32_t data_load_start __asm("__data_load_start");
extern uint32_t bss_start __asm("__bss_start");
extern uint32_t bss_end __asm("__bss_end");

int main(void)
{
    maco_run();
    return 0;
}

void loopy_c_start(void)
{
    volatile uint32_t *dst = &data_start;
    const volatile uint32_t *src = &data_load_start;
    volatile uint32_t *zero = &bss_start;
    while (dst < &data_end) *dst++ = *src++;
    while (zero < &bss_end) *zero++ = 0;
    __asm__ __volatile__("ldc %0, vbr" : : "r"(0x0E000080u));
    (void)main();
    for (;;) {}
}
