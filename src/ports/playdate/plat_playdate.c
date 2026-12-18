/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Playdate application entry point (Playdate C API). GPL-2.0. */
#include "pd_platform.h"
#include "maco_rt.h"
#include "../common/console_backend.h"

PlaydateAPI *maco_pd = NULL;

static int playdate_update(void *userdata) {
    (void)userdata;
    maco_native_frame();
    return 1;
}

#ifdef _WINDLL
__declspec(dllexport)
#endif
int eventHandler(PlaydateAPI *playdate, PDSystemEvent event, uint32_t arg) {
    (void)arg;
    if (event == kEventInit) {
        maco_pd = playdate;
        maco_native_start();
        playdate->system->setUpdateCallback(playdate_update, playdate);
    } else if (event == kEventTerminate) {
        console_video_shutdown();
    }
    return 0;
}

#ifdef TARGET_PLAYDATE
int eventHandlerShim(PlaydateAPI *playdate, PDSystemEvent event, uint32_t arg) {
    return eventHandler(playdate, event, arg);
}
#endif
