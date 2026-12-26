/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 3 application entry point (PSL1GHT runtime). GPL-2.0. */
#include <sys/process.h>
#include "maco_rt.h"

extern void ps3_assets_init(const char *argv0);

SYS_PROCESS_PARAM(1001, 0x100000);

int main(int argc, const char *argv[])
{
    ps3_assets_init(argc > 0 ? argv[0] : (const char *)0);
    maco_run();
    return 0;
}
