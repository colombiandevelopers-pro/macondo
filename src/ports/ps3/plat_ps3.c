/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 3 application entry point (PSL1GHT runtime). GPL-2.0. */
#include <sys/process.h>
#include "maco_rt.h"

SYS_PROCESS_PARAM(1001, 0x100000);

int main(void)
{
    maco_run();
    return 0;
}
