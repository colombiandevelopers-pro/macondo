/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PC-98 native AOT entry point (flat 32-bit, loaded at 0x10000). GPL-2.0. */
#include "maco_rt.h"

__attribute__((section(".text.entry"), noreturn))
void p98_entry(void) {
    maco_run();
    for (;;) __asm__ volatile("hlt");
}
