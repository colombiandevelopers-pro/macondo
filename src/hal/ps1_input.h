/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#ifndef MACONDO_PS1_INPUT_H
#define MACONDO_PS1_INPUT_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint16_t current;
    uint16_t previous;
} Ps1InputState;

static inline void ps1_input_sample(Ps1InputState* state, uint16_t buttons) {
    state->previous = state->current;
    state->current = buttons;
}

static inline bool ps1_input_down(const Ps1InputState* state, uint16_t mask) {
    return mask && (state->current & mask) != mask;
}

static inline bool ps1_input_pressed(const Ps1InputState* state, uint16_t mask) {
    return mask && ((state->previous & ~state->current) & mask) != 0;
}

void hal_ps1_poll_input(void);

#endif
