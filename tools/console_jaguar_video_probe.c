/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Actual-Jaguar backend regression, built as a RAM-loaded program. GPL-2.0. */
#include "../src/ports/common/console_assets.h"
#include "../src/ports/common/audio.h"
#include "game_console_assets.h"
#ifndef JAG_VIDEO_PROBE_MODE
#define JAG_VIDEO_PROBE_MODE 0
#endif
int macondo_console_run(void) {
    hal_init(320,200,"Jaguar hardware blitter probe");
    const ConsoleImage* image=&console_images[0];
    for (;;) {
        hal_begin_frame();
#if JAG_VIDEO_PROBE_MODE == 0
        console_video_image(image,0,0,320,200,0,0,0);
        console_video_overlay(0,0,0,128); /* exactly half the pixels survive */
#elif JAG_VIDEO_PROBE_MODE == 1
        console_video_image(image,5,7,100,80,3,11,0); /* unaligned source/dest */
#else
        console_video_image(image,0,0,16,16,-7,-3,1); /* clipped flipped CPU path */
#endif
        console_audio_update(); console_video_present();
    }
}
