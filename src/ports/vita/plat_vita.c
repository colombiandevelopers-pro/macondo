/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation Vita (VitaSDK/newlib) application entry point. GPL-2.0. */
#include <psp2/kernel/processmgr.h>
#include "maco_rt.h"

int main(void)
{
    maco_run();
    sceKernelExitProcess(0);
    return 0;
}
