/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <stdint.h>
#include "../../hal/hal_gfx.h"
#include "../../hal/ps1_input.h"
#include "../../ports/native/maco_rt.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);

int main(void) {
    hal_init(320, 240, "Macondo PlayStation Native Port");
    maco_native_start();
    while (!hal_should_close()) {
        hal_ps1_poll_input();
        maco_native_frame();
    }
    hal_shutdown();
    return 0;
}
