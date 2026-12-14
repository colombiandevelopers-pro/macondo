/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Xbox entry point. GPL-2.0. */
#include <stdbool.h>
#include "../common/console_backend.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);
extern void console_audio_shutdown(void);
extern void console_video_shutdown(void);
extern bool macondo_xbox_should_quit(void);

int main(void) {
    maco_native_start();
    while (!macondo_xbox_should_quit()) {
        console_hal_poll();
        maco_native_frame();
    }
    console_audio_shutdown();
    console_video_shutdown();
    return 0;
}
