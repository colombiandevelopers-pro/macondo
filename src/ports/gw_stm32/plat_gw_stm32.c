/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Game & Watch 2020/2021 (STM32H7B0, Cortex-M7) entry point. GPL-2.0.
 * startup.S copies .data, clears .bss and calls this function with the DTCM
 * stack ready. The native Macondo AOT runtime then runs until reset. */
#include "maco_rt.h"

void maco_gw_stm32_entry(void) __attribute__((noreturn));
void maco_gw_stm32_entry(void)
{
    maco_run();
    for (;;) {
    }
}
