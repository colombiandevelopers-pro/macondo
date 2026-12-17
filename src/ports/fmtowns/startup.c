/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* FM Towns native AOT entry point. GPL-2.0. */
#include "maco_rt.h"

__attribute__((section(".text.entry"), noreturn))
void fmt_entry(void) {
    maco_run();
    for (;;) {
        __asm__ volatile("hlt");
    }
}
