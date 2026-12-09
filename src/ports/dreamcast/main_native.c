/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "../common/console_backend.h"
#include "../../ports/native/maco_rt.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);

int main(void) {
    maco_native_start();
    for (;;) {
        console_hal_poll();
        maco_native_frame();
    }
}
