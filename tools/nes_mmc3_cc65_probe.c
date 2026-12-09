/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Experimental cc65 fastcall event ABI probe. No engine runtime included. */
#include <stdint.h>

#define BYTE(address) (*(volatile uint8_t *)(address))
extern void __fastcall__ probe_inner_thunk(uint8_t value);
extern uint8_t __fastcall__ probe_read_bank(uint8_t bank);

#pragma code-name(push, "EVENT3")
void __fastcall__ probe_cc65_outer(uint8_t value) {
    BYTE(0x0209) = value;
    probe_inner_thunk(0x43);
    BYTE(0x020B) = (uint8_t)(value ^ 0x7B);
}
#pragma code-name(pop)

#pragma code-name(push, "EVENT4")
void __fastcall__ probe_cc65_inner(uint8_t value) {
    BYTE(0x020A) = value;
    BYTE(0x020C) = probe_read_bank(5);
    /* The helper must have restored R7 to the inner event's own code bank. */
    BYTE(0x020D) = BYTE(0xA000);
}
#pragma code-name(pop)
