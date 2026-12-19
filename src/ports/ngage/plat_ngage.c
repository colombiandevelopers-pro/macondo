/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Nokia N-Gage (Symbian 6.1/EKA1, ARMv4T) entry point. GPL-2.0.
 * The EKA1 bootstrap calls this entry directly from the loaded E32 code
 * segment with a valid user stack. */
#include "maco_rt.h"

void _start(void) __attribute__((section(".text._start"), noreturn));
void _start(void)
{
    maco_run();
    for (;;) {
    }
}
