/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Independent second DLL: ordinary menu/input helpers, not Chipmunk.
 * It demonstrates binding functions from another library in the same game. */
#include "../../../src/vm/native_plugin.h"
#include <stddef.h>

/* Wrap a menu index 1..5 after a signed delta. */
MACONDO_PLUGIN_EXPORT int16_t menu_wrap(void *state, int16_t current, int16_t delta) {
    int value = ((int)current - 1 + delta) % 5;
    (void)state;
    if (value < 0) value += 5;
    return (int16_t)(value + 1);
}

/* Convert separate LEFT/RIGHT booleans to -1, 0 or +1. */
MACONDO_PLUGIN_EXPORT int16_t menu_axis(void *state, int16_t left, int16_t right) {
    (void)state;
    return (int16_t)((right != 0) - (left != 0));
}

/* ABI v1 still requires the legacy dispatch callback, even when a game uses
 * only named functions. This library has no state or shutdown work. */
static int16_t unused_dispatch(void *state, uint8_t op, int16_t a, int16_t b) {
    (void)state; (void)op; (void)a; (void)b; return -1;
}
static const MacondoPluginV1 api = {MACONDO_PLUGIN_ABI_VERSION, sizeof(MacondoPluginV1), NULL, NULL, unused_dispatch};
MACONDO_PLUGIN_EXPORT const MacondoPluginV1 *macondo_plugin_v1(void) { return &api; }
