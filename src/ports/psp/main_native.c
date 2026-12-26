/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PSP entry point. GPL-2.0. */
#include "../common/console_backend.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);
extern void console_audio_shutdown(void);
extern void console_video_shutdown(void);
extern void psp_assets_init(const char *argv0);

int main(int argc, char *argv[]) {
    psp_assets_init(argc > 0 ? argv[0] : (const char *)0);
    maco_native_start();
    for (;;) {
        console_hal_poll();
        maco_native_frame();
    }
    console_audio_shutdown();
    console_video_shutdown();
    return 0;
}
