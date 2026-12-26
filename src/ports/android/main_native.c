/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Android NativeActivity entry point. GPL-2.0. */
#include <android_native_app_glue.h>

struct android_app;

extern void maco_native_start(void);
extern void maco_native_frame(void);
extern void console_hal_poll(void);
extern void console_audio_shutdown(void);
extern void console_video_shutdown(void);
extern void android_set_app(struct android_app *state);
extern void android_app_cmd(struct android_app *state, int32_t command);
extern void android_storage_init(struct android_app *state);
extern void android_assets_init(struct android_app *state);

static void app_command(struct android_app *state, int32_t command) {
    android_app_cmd(state, command);
}

void android_main(struct android_app *state) {
    android_set_app(state);
    state->onAppCmd = app_command;
    android_storage_init(state);
    android_assets_init(state);

    while (!state->window && !state->destroyRequested) {
        int events;
        struct android_poll_source *source;
        int timeout = state->window ? 0 : -1;
        if (ALooper_pollOnce(timeout, NULL, &events, (void **)&source) < 0) break;
        if (source) source->process(state, source);
    }
    if (state->destroyRequested) return;

    maco_native_start();
    while (!state->destroyRequested) {
        int events;
        struct android_poll_source *source;
        while (ALooper_pollOnce(0, NULL, &events, (void **)&source) >= 0) {
            if (source) source->process(state, source);
            if (state->destroyRequested) break;
        }
        if (state->destroyRequested) break;
        console_hal_poll();
        maco_native_frame();
    }
    console_audio_shutdown();
    console_video_shutdown();
}
