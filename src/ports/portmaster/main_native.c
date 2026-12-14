/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../native/maco_rt.h"

extern void maco_native_start(void);
extern void maco_native_frame(void);
extern bool portmaster_should_quit(void);

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;
    maco_native_start();
    while (!portmaster_should_quit()) {
        console_hal_poll();
        maco_native_frame();
    }
    console_audio_shutdown();
    console_video_shutdown();
    return 0;
}
