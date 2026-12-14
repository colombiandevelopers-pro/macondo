/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <emscripten.h>
#include "../common/console_backend.h"
#include "../native/maco_rt.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);

static double next_tick_ms = 0.0;
static const double frame_step_ms = 1000.0 / 60.0;

static void wasm_frame_step(void) {
    double now = emscripten_get_now();
    if (next_tick_ms <= 0.0) {
        next_tick_ms = now;
    }
    int steps = 0;
    while (now + 1.0 >= next_tick_ms && steps < 3) {
        console_hal_poll();
        maco_native_frame();
        next_tick_ms += frame_step_ms;
        steps++;
    }
    if (now - next_tick_ms > frame_step_ms * 4.0) {
        next_tick_ms = now;
    }
}

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;
    maco_native_start();
    next_tick_ms = emscripten_get_now() + frame_step_ms;
    emscripten_set_main_loop(wasm_frame_step, 0, 1);
    return 0;
}
