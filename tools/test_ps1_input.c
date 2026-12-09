/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include "../src/hal/ps1_input.h"

#define START (1u << 3)
#define CROSS (1u << 14)
#define CIRCLE (1u << 13)

int main(void) {
    Ps1InputState input = {0xffff, 0xffff};
    ps1_input_sample(&input, 0xffff);
    assert(!ps1_input_pressed(&input, START));
    ps1_input_sample(&input, (uint16_t)~START);
    assert(ps1_input_down(&input, START));
    assert(ps1_input_pressed(&input, START));
    assert(ps1_input_pressed(&input, START)); /* stable for the whole frame */
    ps1_input_sample(&input, (uint16_t)~START);
    assert(ps1_input_down(&input, START));
    assert(!ps1_input_pressed(&input, START));
    ps1_input_sample(&input, 0xffff);
    assert(!ps1_input_down(&input, START));
    ps1_input_sample(&input, (uint16_t)~START);
    assert(ps1_input_pressed(&input, START));
    ps1_input_sample(&input, (uint16_t)~CROSS);
    assert(ps1_input_pressed(&input, CROSS | CIRCLE));
    ps1_input_sample(&input, (uint16_t)~(CROSS | CIRCLE));
    assert(ps1_input_pressed(&input, CROSS | CIRCLE));
    ps1_input_sample(&input, 0xffff); /* disconnected/released */
    assert(!ps1_input_pressed(&input, START));
    return 0;
}
