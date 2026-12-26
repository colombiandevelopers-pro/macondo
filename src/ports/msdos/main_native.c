/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <allegro.h>
#include "../common/console_backend.h"
#include "../native/maco_rt.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);
extern void macondo_mac_init(const char *argv0);

int main(int argc, char *argv[]) {
    macondo_mac_init(argc > 0 ? argv[0] : NULL);
    maco_native_start();
    for (;;) {
        console_hal_poll();
        maco_native_frame();
    }
    return 0;
}
END_OF_MAIN()
