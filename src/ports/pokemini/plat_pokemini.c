/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Pokemon Mini (S1C88) cartridge entry point. GPL-2.0. */
#include <stdint.h>
#include "maco_rt.h"

int main(void)
{
    maco_run();
    return 0;
}

void _exit(int code)
{
    (void)code;
    for (;;) {
    }
}
